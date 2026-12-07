package main

import (
	"encoding/binary"
	"fmt"
	"image"
	"os"
	"syscall"
	"unsafe"
)

type fbChannel struct{ Offset, Length, MSBRight uint32 }
type fbVar struct {
	Xres, Yres, Xvirtual, Yvirtual, Xoffset, Yoffset, Bpp, Grayscale                                                                                              uint32
	Red, Green, Blue, Transp                                                                                                                                      fbChannel
	Nonstd, Activate, Height, Width, AccelFlags, Pixclock, LeftMargin, RightMargin, UpperMargin, LowerMargin, HSyncLen, VSyncLen, Sync, VMode, Rotate, Colorspace uint32
	Reserved                                                                                                                                                      [4]uint32
}
type fbFixed struct {
	ID                        [16]byte
	Start                     uint64
	Memory, Type, Aux, Visual uint32
	Xpan, Ypan, Ywrap         uint16
	Line                      uint32
	MMIO                      uint64
	MMIOLen, Accel            uint32
	Capabilities              uint16
	Reserved                  [2]uint16
}
type frame struct {
	fd                                 *os.File
	data                               []byte
	width, height, stride, offset, bpp int
	lut                                [3][256]uint32
	opaque                             uint32
	bgra                               bool
}

func ioctl(fd uintptr, req uintptr, arg uintptr) error {
	_, _, e := syscall.Syscall(syscall.SYS_IOCTL, fd, req, arg)
	if e != 0 {
		return e
	}
	return nil
}
func mask(ch fbChannel, value int) uint32 {
	if ch.Length == 0 {
		return 0
	}
	return uint32((uint64(value)*((1<<ch.Length)-1)+127)/255) << ch.Offset
}
func openFrame(path string) (*frame, error) {
	f, e := os.OpenFile(path, os.O_RDWR, 0)
	if e != nil {
		return nil, e
	}
	ok := false
	defer func() {
		if !ok {
			f.Close()
		}
	}()
	var v fbVar
	var fixed fbFixed
	if e = ioctl(f.Fd(), 0x4600, uintptr(unsafe.Pointer(&v))); e != nil {
		return nil, e
	}
	if e = ioctl(f.Fd(), 0x4602, uintptr(unsafe.Pointer(&fixed))); e != nil {
		return nil, e
	}
	bpp := int(v.Bpp / 8)
	if !(v.Bpp == 16 || v.Bpp == 24 || v.Bpp == 32) || v.Xres < 320 || v.Yres < 240 || v.Xres > 8192 || v.Yres > 8192 || fixed.Type != 0 || (fixed.Visual != 2 && fixed.Visual != 4) {
		return nil, fmt.Errorf("unsupported framebuffer %dx%d, %d bpp", v.Xres, v.Yres, v.Bpp)
	}
	for _, ch := range []fbChannel{v.Red, v.Green, v.Blue, v.Transp} {
		if ch.MSBRight != 0 || ch.Length > 16 || ch.Offset+ch.Length > v.Bpp {
			return nil, fmt.Errorf("unsupported pixel format")
		}
	}
	first := int(v.Yoffset)*int(fixed.Line) + int(v.Xoffset)*bpp
	span := first + (int(v.Yres)-1)*int(fixed.Line) + int(v.Xres)*bpp
	if fixed.Line < uint32((v.Xoffset+v.Xres)*uint32(bpp)) || first < 0 || span <= 0 || span > int(fixed.Memory) || span > 320<<20 {
		return nil, fmt.Errorf("invalid framebuffer aperture")
	}
	data, e := syscall.Mmap(int(f.Fd()), 0, span, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED)
	if e != nil {
		return nil, e
	}
	a := &frame{fd: f, data: data, width: int(v.Xres), height: int(v.Yres), stride: int(fixed.Line), offset: first, bpp: bpp, opaque: mask(v.Transp, 255)}
	for n, ch := range []fbChannel{v.Red, v.Green, v.Blue} {
		for i := 0; i < 256; i++ {
			a.lut[n][i] = mask(ch, i)
		}
	}
	a.bgra = bpp == 4 && v.Red.Offset == 16 && v.Green.Offset == 8 && v.Blue.Offset == 0 && v.Red.Length == 8 && v.Green.Length == 8 && v.Blue.Length == 8
	ok = true
	return a, nil
}
func (f *frame) close() { syscall.Munmap(f.data); f.fd.Close() }
func (f *frame) present(src *image.RGBA, clip image.Rectangle) {
	clip = clip.Intersect(src.Bounds())
	if clip.Empty() {
		return
	}
	for y := clip.Min.Y; y < clip.Max.Y; y++ {
		x := clip.Min.X
		di := f.offset + y*f.stride + x*f.bpp
		si := src.PixOffset(x, y)
		for ; x < clip.Max.X; x++ {
			r, g, b := src.Pix[si], src.Pix[si+1], src.Pix[si+2]
			si += 4
			if f.bgra {
				f.data[di] = b
				f.data[di+1] = g
				f.data[di+2] = r
				f.data[di+3] = byte(f.opaque >> 24)
				di += 4
				continue
			}
			v := f.lut[0][r] | f.lut[1][g] | f.lut[2][b] | f.opaque
			switch f.bpp {
			case 2:
				binary.LittleEndian.PutUint16(f.data[di:], uint16(v))
			case 3:
				f.data[di] = byte(v)
				f.data[di+1] = byte(v >> 8)
				f.data[di+2] = byte(v >> 16)
			case 4:
				binary.LittleEndian.PutUint32(f.data[di:], v)
			}
			di += f.bpp
		}
	}
}
