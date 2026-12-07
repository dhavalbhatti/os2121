package main

import (
	"fmt"
	"os"
	"os/exec"
	"strconv"
	"syscall"
	"time"
	"unicode/utf8"
	"unsafe"
)

type input struct {
	kind, text      string
	dx, dy          int
	click, absolute bool
}
type console struct {
	f        *os.File
	original syscall.Termios
	oldMode  int32
}

func ttyMode() (out *console, err error) {
	f, e := os.OpenFile("/dev/tty1", os.O_RDWR|syscall.O_NOCTTY, 0)
	if e != nil {
		return nil, e
	}
	// fbdev can display our pixels even while keystrokes go to a different
	// virtual terminal. Verify VT1 is foreground before acquiring the display.
	if e = activate("1"); e != nil {
		f.Close()
		return nil, e
	}
	c := &console{f: f}
	if e = ioctl(f.Fd(), syscall.TCGETS, uintptr(unsafe.Pointer(&c.original))); e != nil {
		f.Close()
		return nil, e
	}
	if e = ioctl(f.Fd(), 0x4b3b, uintptr(unsafe.Pointer(&c.oldMode))); e != nil {
		f.Close()
		return nil, e
	}
	t := c.original
	t.Iflag &^= syscall.IXON | syscall.ICRNL | syscall.ISTRIP
	t.Lflag &^= syscall.ICANON | syscall.ECHO | syscall.IEXTEN | syscall.ISIG
	t.Cc[syscall.VMIN] = 0
	t.Cc[syscall.VTIME] = 1
	if e = ioctl(f.Fd(), syscall.TCSETS, uintptr(unsafe.Pointer(&t))); e != nil {
		f.Close()
		return nil, e
	}
	if e = ioctl(f.Fd(), 0x4b3a, 1); e != nil {
		c.close()
		return nil, e
	}
	return c, nil
}
func (c *console) close() {
	// This initrd owns VT1. Returning in KD_GRAPHICS can silently refuse the
	// subsequent VT switch on fbcon, even if VT_ACTIVATE itself succeeded.
	ioctl(c.f.Fd(), 0x4b3a, 0)
	ioctl(c.f.Fd(), syscall.TCSETS, uintptr(unsafe.Pointer(&c.original)))
	c.f.Close()
}
func activate(n string) error {
	i, e := strconv.Atoi(n)
	if e != nil || i < 1 || i > 63 {
		return fmt.Errorf("invalid virtual terminal")
	}
	f, e := os.OpenFile("/dev/tty0", os.O_RDWR|syscall.O_NOCTTY, 0)
	if e != nil {
		return e
	}
	defer f.Close()
	// VT_WAITACTIVE has no timeout. Verify that the user's actual console
	// changed, giving guided a chance to recover visibly on VT1 on failure.
	if e = ioctl(f.Fd(), 0x5606, uintptr(i)); e != nil {
		return fmt.Errorf("switch to tty%d: %w", i, e)
	}
	deadline := time.Now().Add(2 * time.Second)
	var vt struct{ Active, Signal, State uint16 }
	for {
		if e = ioctl(f.Fd(), 0x5603, uintptr(unsafe.Pointer(&vt))); e != nil {
			return fmt.Errorf("read active console: %w", e)
		}
		if int(vt.Active) == i {
			return nil
		}
		if time.Now().After(deadline) {
			return fmt.Errorf("tty%d is still active after a request for tty%d", vt.Active, i)
		}
		time.Sleep(25 * time.Millisecond)
	}
}
func backend() int {
	tty, e := os.OpenFile("/dev/tty5", os.O_RDWR|syscall.O_NOCTTY, 0)
	if e != nil {
		fmt.Fprintf(os.Stderr, "Open Debian installer console: %v\n", e)
		return 2
	}
	defer tty.Close()
	cmd := exec.Command("/usr/bin/debconf", "-o", "d-i", "/os2121/menu")
	cmd.Stdin = tty
	cmd.Stdout = tty
	cmd.Stderr = tty
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true, Setctty: true, Ctty: 0}
	if e = cmd.Run(); e != nil {
		fmt.Fprintf(os.Stderr, "Debian installer console: %v\n", e)
		if ex, ok := e.(*exec.ExitError); ok {
			return ex.ExitCode()
		}
		return 2
	}
	return 0
}

var sequences = map[string]string{"\x1b[A": "up", "\x1b[B": "down", "\x1b[C": "right", "\x1b[D": "left", "\x1b[Z": "backtab", "\x1bOA": "up", "\x1bOB": "down", "\x1bOC": "right", "\x1bOD": "left", "\x1b[H": "home", "\x1b[F": "end", "\x1b[3~": "delete"}

func keyboard(f *os.File, out chan<- input) {
	fd := int(f.Fd())
	var buf [128]byte
	var pending []byte
	for {
		n, err := syscall.Read(fd, buf[:])
		if err == syscall.EINTR {
			continue
		}
		if err != nil {
			return
		}
		idle := n == 0
		pending = append(pending, buf[:n]...)
		for len(pending) > 0 {
			ch := pending[0]
			if ch == 27 {
				matched := false
				for seq, key := range sequences {
					if len(pending) >= len(seq) && string(pending[:len(seq)]) == seq {
						out <- input{kind: key}
						pending = pending[len(seq):]
						matched = true
						break
					}
				}
				if matched {
					continue
				}
				if !idle && len(pending) < 7 {
					break
				}
				out <- input{kind: "escape"}
				pending = pending[1:]
				continue
			}
			switch ch {
			case '\t':
				out <- input{kind: "tab"}
			case '\r', '\n':
				out <- input{kind: "enter"}
			case 8, 127:
				out <- input{kind: "backspace"}
			case 21:
				out <- input{kind: "clear"}
			default:
				if ch >= 32 {
					if !utf8.FullRune(pending) && !idle {
						break
					}
					r, n := utf8.DecodeRune(pending)
					if r != utf8.RuneError {
						out <- input{kind: "text", text: string(r)}
					}
					pending = pending[n:]
					continue
				}
			}
			if ch >= 128 && !utf8.FullRune(pending) && !idle {
				break
			}
			pending = pending[1:]
		}
	}
}
