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
	kind, text string
	dx, dy     int
	click      bool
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
	ioctl(c.f.Fd(), syscall.TCSETS, uintptr(unsafe.Pointer(&c.original)))
	ioctl(c.f.Fd(), 0x4b3a, uintptr(c.oldMode))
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
	if e = ioctl(f.Fd(), 0x5606, uintptr(i)); e != nil {
		return e
	}
	return ioctl(f.Fd(), 0x5607, uintptr(i))
}
func backend() int {
	tty, e := os.OpenFile("/dev/tty5", os.O_RDWR|syscall.O_NOCTTY, 0)
	if e != nil {
		return 2
	}
	defer tty.Close()
	cmd := exec.Command("/usr/bin/debconf", "-o", "d-i", "/os2121/menu")
	cmd.Stdin = tty
	cmd.Stdout = tty
	cmd.Stderr = tty
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true, Setctty: true, Ctty: 0}
	if e = cmd.Run(); e != nil {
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
func mouse(out chan<- input) {
	f, e := os.Open("/dev/input/mice")
	if e != nil {
		return
	}
	defer f.Close()
	var packet [3]byte
	var i int
	pressed := false
	var buf [48]byte
	for {
		n, e := f.Read(buf[:])
		if e != nil {
			return
		}
		for _, v := range buf[:n] {
			if i == 0 && v&8 == 0 {
				continue
			}
			packet[i] = v
			i++
			if i < 3 {
				continue
			}
			i = 0
			if packet[0]&0xc0 != 0 {
				continue
			}
			next := packet[0]&1 != 0
			dx, dy := int(packet[1]), int(packet[2])
			if packet[0]&16 != 0 {
				dx -= 256
			}
			if packet[0]&32 != 0 {
				dy -= 256
			}
			nextEvent := input{kind: "mouse", dx: dx, dy: -dy, click: next && !pressed}
			pressed = next
			if dx != 0 || dy != 0 || nextEvent.click {
				out <- nextEvent
			}
		}
		if n == 0 {
			time.Sleep(10 * time.Millisecond)
		}
	}
}
