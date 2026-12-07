package main

import (
	"flag"
	"fmt"
	"image"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"
	_ "time/tzdata"
)

func run() int {
	if len(os.Args) < 2 {
		return 1
	}
	mode := os.Args[1]
	switch mode {
	case "activate":
		if len(os.Args) != 3 {
			return 1
		}
		if err := activate(os.Args[2]); err != nil {
			fmt.Fprintln(os.Stderr, "Magnesium console:", err)
			return 1
		}
		return 0
	case "backend":
		return backend()
	case "setup", "progress":
	default:
		return 1
	}
	args := flag.NewFlagSet("os2121-install-ui", flag.ContinueOnError)
	answers := args.String("answers", "/run/os2121/answers", "Installer answers directory")
	disks := args.String("disks", "/run/os2121/disks", "Eligible devices")
	status := args.String("status", "/run/os2121/status", "Installer status")
	if err := args.Parse(os.Args[2:]); err != nil {
		return 1
	}
	frame, err := openFrame("/dev/fb0")
	if err != nil {
		fmt.Fprintln(os.Stderr, "Magnesium display:", err)
		return 1
	}
	defer frame.close()
	c, err := newCanvas(frame.width, frame.height)
	if err != nil {
		fmt.Fprintln(os.Stderr, "Magnesium artwork:", err)
		return 1
	}
	tty, err := ttyMode()
	if err != nil {
		return 1
	}
	defer tty.close()
	s := &wizard{mode: mode, answers: *answers, disksPath: *disks, statusPath: *status, phase: "working", progressText: "Starting the Debian installer", values: map[string]string{}, boxes: map[string]image.Rectangle{}}
	for id, choices := range pickers {
		s.values[id] = choices[0].key
	}
	if mode == "setup" {
		s.message = printable(smallFile(filepath.Join(filepath.Dir(*answers), "error")))
		s.loadLinks()
		s.loadDisks()
	} else {
		s.progress()
	}
	s.firstFocus()
	events := make(chan input, 128)
	go keyboard(tty.f, events)
	go pointerInput(events, frame.width, frame.height)
	terminate := make(chan os.Signal, 1)
	signal.Notify(terminate, syscall.SIGTERM, syscall.SIGINT, syscall.SIGHUP)
	defer signal.Stop(terminate)
	ticks := time.NewTicker(100 * time.Millisecond)
	defer ticks.Stop()
	pointer := image.Pt(frame.width/2, frame.height/2)
	showPointer := false
	var zone string
	location := time.UTC
	updateClock := func() bool {
		if zone != s.values["zone"] {
			zone = s.values["zone"]
			tz, e := time.LoadLocation(zone)
			if e == nil {
				location = tz
			}
		}
		value := time.Now().In(location).Format("15:04")
		if value == s.clock {
			return false
		}
		s.clock = value
		return true
	}
	dirty := true
	updateClock()
	lastPaint := time.Time{}
	repaint := func() {
		c.paint(s, pointer, showPointer)
		frame.present(c.img, c.img.Bounds())
		dirty = false
		lastPaint = time.Now()
	}
	for {
		if dirty && (lastPaint.IsZero() || time.Since(lastPaint) > 30*time.Millisecond) {
			repaint()
		}
		select {
		case <-terminate:
			return 1
		case <-ticks.C:
			if updateClock() {
				dirty = true
			}
			if mode == "progress" && s.progress() {
				dirty = true
			}
		case e := <-events:
			if e.kind == "mouse" {
				showPointer = true
				if e.absolute {
					pointer = image.Pt(e.dx, e.dy)
				} else {
					pointer = pointer.Add(image.Pt(e.dx, e.dy))
				}
				pointer.X = max(0, min(frame.width-1, pointer.X))
				pointer.Y = max(0, min(frame.height-1, pointer.Y))
				if e.click {
					// Rendering also defines the hitboxes. A new status can publish
					// a prompt between display frames, so resolve from the current view.
					if dirty {
						repaint()
					}
					if result := s.tap(pointer); result >= 0 {
						return result
					}
				}
			} else {
				showPointer = false
				if result := s.handle(e); result >= 0 {
					return result
				}
			}
			if e.kind != "mouse" {
				updateClock()
			}
			dirty = true
		}
	}
}
func (s *wizard) tap(pointer image.Point) int {
	if b, ok := s.boxes["answer-prev"]; ok && pointer.In(b) && s.question != nil && !s.question.submitted {
		s.focus = "answer"
		s.question.change(-1)
		return -1
	}
	for _, control := range s.focusable() {
		b, exists := s.boxes[control.id]
		if !exists || !pointer.In(b) {
			continue
		}
		s.focus = control.id
		if control.kind == "text" || control.kind == "password" {
			return -1
		}
		return s.action(control.id)
	}
	return -1
}
func main() { os.Exit(run()) }
