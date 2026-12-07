package main

import (
	"path/filepath"
	"syscall"
	"time"
	"unsafe"
)

// Linux evdev constants used by the native, pre-X11 installer.
const (
	evSync     = 0
	evKey      = 1
	evRel      = 2
	evAbs      = 3
	synReport  = 0
	synDropped = 3
	btnLeft    = 0x110
	btnTouch   = 0x14a
)

type axisRange struct {
	value, min, max, fuzz, flat, resolution int32
}

func (a axisRange) pixel(size int) int {
	if size <= 1 || a.max <= a.min {
		return 0
	}
	v := max(a.min, min(a.max, a.value))
	span := int64(a.max) - int64(a.min)
	return int(((int64(v)-int64(a.min))*int64(size-1) + span/2) / span)
}

func evRequest(number int, size uintptr) uintptr {
	return (uintptr(2) << 30) | (size << 16) | (uintptr('E') << 8) | uintptr(number)
}

func evBits(fd, number int, dest []byte) error {
	return ioctl(uintptr(fd), evRequest(number, uintptr(len(dest))), uintptr(unsafe.Pointer(&dest[0])))
}

func evBit(bits []byte, index int) bool {
	return index/8 < len(bits) && bits[index/8]&(1<<uint(index%8)) != 0
}

func evAxis(fd, code int) (axisRange, bool) {
	var a axisRange
	err := ioctl(uintptr(fd), evRequest(0x40+code, unsafe.Sizeof(a)), uintptr(unsafe.Pointer(&a)))
	return a, err == nil && a.max > a.min
}

type pointerReport struct {
	width, height                                  int
	absolute, left, touch, moved, clicked, dropped bool
	x, y                                           axisRange
	dx, dy                                         int
}

func (p *pointerReport) process(kind, code uint16, value int32) (event input, emit bool) {
	switch kind {
	case evSync:
		if code == synDropped {
			p.dropped = true
			p.dx, p.dy, p.clicked, p.moved = 0, 0, false, false
		}
		if code != synReport || p.dropped {
			return
		}
		emit = p.clicked || p.moved
		event = input{kind: "mouse", absolute: p.absolute, click: p.clicked, dx: p.dx, dy: p.dy}
		if p.absolute {
			event.dx, event.dy = p.x.pixel(p.width), p.y.pixel(p.height)
		}
		p.dx, p.dy, p.moved, p.clicked = 0, 0, false, false
	case evKey:
		if p.dropped || (code != btnLeft && code != btnTouch) || (value != 0 && value != 1) {
			return
		}
		held := p.left || p.touch
		if code == btnLeft {
			p.left = value != 0
		} else {
			p.touch = value != 0
		}
		p.clicked = p.clicked || !held && (p.left || p.touch)
	case evRel:
		if p.dropped || p.absolute || value == 0 {
			return
		}
		switch code {
		case 0:
			p.dx += int(value)
		case 1:
			p.dy += int(value)
		default:
			return
		}
		p.moved = true
	case evAbs:
		if p.dropped || !p.absolute {
			return
		}
		switch code {
		case 0:
			p.moved = p.moved || p.x.value != value
			p.x.value = value
		case 1:
			p.moved = p.moved || p.y.value != value
			p.y.value = value
		}
	}
	return
}

func (p *pointerReport) resync(fd int) bool {
	if p.absolute {
		x, xok := evAxis(fd, 0)
		y, yok := evAxis(fd, 1)
		if !xok || !yok {
			return false
		}
		p.x, p.y = x, y
	}
	var keys [96]byte
	if evBits(fd, 0x18, keys[:]) != nil {
		return false
	}
	p.left, p.touch = evBit(keys[:], btnLeft), evBit(keys[:], btnTouch)
	p.dx, p.dy, p.clicked, p.moved, p.dropped = 0, 0, false, false, false
	return true
}

type nativePointer struct {
	fd      int
	path    string
	report  pointerReport
	legacy  bool
	packet  [3]byte
	partial int
}

func (p *nativePointer) priority() int {
	if p == nil {
		return 0
	}
	if p.legacy {
		return 1
	}
	if p.report.absolute {
		return 3
	}
	return 2
}

func openEvent(path string, width, height int) *nativePointer {
	fd, err := syscall.Open(path, syscall.O_RDONLY|syscall.O_NONBLOCK|syscall.O_CLOEXEC, 0)
	if err != nil {
		return nil
	}
	ok := false
	defer func() {
		if !ok {
			syscall.Close(fd)
		}
	}()
	var keys [96]byte
	var abs, rel [8]byte
	if evBits(fd, 0x20+evKey, keys[:]) != nil || (!evBit(keys[:], btnLeft) && !evBit(keys[:], btnTouch)) {
		return nil
	}
	p := &nativePointer{fd: fd, path: path, report: pointerReport{width: width, height: height}}
	if evBits(fd, 0x20+evAbs, abs[:]) == nil && evBit(abs[:], 0) && evBit(abs[:], 1) {
		p.report.absolute = true
		if !p.report.resync(fd) {
			return nil
		}
	} else {
		if evBits(fd, 0x20+evRel, rel[:]) != nil || !evBit(rel[:], 0) || !evBit(rel[:], 1) {
			return nil
		}
		if !p.report.resync(fd) {
			return nil
		}
	}
	ok = true
	return p
}

func choosePointer(current *nativePointer, width, height int) *nativePointer {
	// A VMware virtual tablet can appear after the legacy relative mouse. Use a
	// single source at any instant so one physical press cannot trigger two UI actions.
	if current.priority() == 3 {
		return current
	}
	nodes, _ := filepath.Glob("/dev/input/event*")
	best := current
	for _, node := range nodes {
		if current != nil && node == current.path {
			continue
		}
		p := openEvent(node, width, height)
		if p == nil {
			continue
		}
		if p.priority() <= best.priority() {
			syscall.Close(p.fd)
			continue
		}
		if best != nil && best != current {
			syscall.Close(best.fd)
		}
		best = p
		if best.priority() == 3 {
			break
		}
	}
	if best == nil {
		const path = "/dev/input/mice"
		fd, err := syscall.Open(path, syscall.O_RDONLY|syscall.O_NONBLOCK|syscall.O_CLOEXEC, 0)
		if err == nil {
			best = &nativePointer{fd: fd, path: path, legacy: true}
		}
	}
	return best
}

type evRecord struct {
	time       syscall.Timeval
	kind, code uint16
	value      int32
}

func (p *nativePointer) legacyInput(b byte, out chan<- input) {
	if p.partial == 0 && b&8 == 0 {
		return
	}
	p.packet[p.partial] = b
	p.partial++
	if p.partial < 3 {
		return
	}
	p.partial = 0
	flags := p.packet[0]
	pressed := flags&1 != 0
	click := pressed && !p.report.left
	p.report.left = pressed
	dx, dy := int(p.packet[1]), int(p.packet[2])
	if flags&16 != 0 {
		dx -= 256
	}
	if flags&32 != 0 {
		dy -= 256
	}
	if flags&192 != 0 {
		dx, dy = 0, 0
	}
	if dx != 0 || dy != 0 || click {
		out <- input{kind: "mouse", dx: dx, dy: -dy, click: click}
	}
}

func (p *nativePointer) read(out chan<- input) bool {
	var records [32]evRecord
	recordSize := int(unsafe.Sizeof(records[0]))
	data := unsafe.Slice((*byte)(unsafe.Pointer(&records[0])), len(records)*recordSize)
	n, e := syscall.Read(p.fd, data)
	if e == syscall.EAGAIN || e == syscall.EINTR {
		return true
	}
	if e != nil || n <= 0 {
		return false
	}
	if p.legacy {
		for _, v := range data[:n] {
			p.legacyInput(v, out)
		}
		return true
	}
	if n%recordSize != 0 {
		return false
	}
	for _, r := range records[:n/recordSize] {
		if p.report.dropped && r.kind == evSync && r.code == synReport {
			if !p.report.resync(p.fd) {
				return false
			}
			continue
		}
		if event, emit := p.report.process(r.kind, r.code, r.value); emit {
			out <- event
		}
	}
	return true
}

// Early kernels without an available epoll descriptor still support the same
// nonblocking input protocol and exclusive source selection.
func pollingPointerInput(out chan<- input, width, height int) {
	var source *nativePointer
	var nextScan time.Time
	for {
		if !time.Now().Before(nextScan) {
			next := choosePointer(source, width, height)
			if next != source && source != nil {
				syscall.Close(source.fd)
			}
			source = next
			nextScan = time.Now().Add(time.Second)
		}
		if source == nil {
			time.Sleep(time.Until(nextScan))
			continue
		}
		if !source.read(out) {
			syscall.Close(source.fd)
			source = nil
			nextScan = time.Time{}
		}
		time.Sleep(12 * time.Millisecond)
	}
}

func pointerInput(out chan<- input, width, height int) {
	poll, err := syscall.EpollCreate1(syscall.EPOLL_CLOEXEC)
	if err != nil {
		pollingPointerInput(out, width, height)
		return
	}
	defer syscall.Close(poll)
	var source *nativePointer
	var nextScan time.Time
	var ready [1]syscall.EpollEvent
	for {
		if !time.Now().Before(nextScan) {
			next := choosePointer(source, width, height)
			if next != source {
				if source != nil {
					syscall.Close(source.fd)
				}
				source = next
				if source != nil {
					interest := syscall.EpollEvent{Events: syscall.EPOLLIN, Fd: int32(source.fd)}
					if syscall.EpollCtl(poll, syscall.EPOLL_CTL_ADD, source.fd, &interest) != nil {
						syscall.Close(source.fd)
						source = nil
					}
				}
			}
			nextScan = time.Now().Add(time.Second)
		}
		timeout := max(1, int(time.Until(nextScan).Milliseconds()))
		n, e := syscall.EpollWait(poll, ready[:], timeout)
		if e == syscall.EINTR {
			continue
		}
		if e != nil {
			return
		}
		if n == 0 || source == nil {
			continue
		}
		if ready[0].Events&(syscall.EPOLLHUP|syscall.EPOLLERR) != 0 || !source.read(out) {
			syscall.Close(source.fd)
			source = nil
			nextScan = time.Time{}
		}
	}
}
