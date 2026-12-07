package main

import (
	"embed"
	"encoding/json"
	"fmt"
	"image"
	"image/color"
	"image/draw"
	"image/png"
	"math"
	"strconv"
	"strings"
)

//go:embed assets/glyphs.json assets/glyphs-*.png assets/magnesium.png
var visualFiles embed.FS

type ink = color.RGBA

var (
	snow      = ink{250, 250, 250, 255}
	chalk     = ink{241, 240, 237, 255}
	mutedInk  = ink{193, 193, 187, 255}
	magnesium = ink{232, 227, 214, 255}
	coal      = ink{22, 23, 23, 255}
	fieldInk  = ink{41, 42, 43, 255}
	rule      = ink{90, 90, 85, 255}
	alertInk  = ink{255, 207, 174, 255}
)

type atlasFace struct {
	size   int
	page   *image.Gray
	glyphs map[string][7]int
}

type canvas struct {
	img                *image.RGBA
	wall               *image.RGBA
	logo               *image.NRGBA
	faces              []atlasFace
	unit, w, h, header float64
}

func artwork(name string) (image.Image, error) {
	file, err := visualFiles.Open("assets/" + name)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	return png.Decode(file)
}

func newCanvas(width, height int) (*canvas, error) {
	if width <= 0 || height <= 0 {
		return nil, fmt.Errorf("invalid display dimensions")
	}
	c := &canvas{img: image.NewRGBA(image.Rect(0, 0, width, height))}
	c.unit = math.Min(float64(width)/1120, float64(height)/700)
	c.w, c.h = float64(width)/c.unit, float64(height)/c.unit
	c.header = math.Min(68, math.Max(48, c.h*.069))
	meta, err := visualFiles.ReadFile("assets/glyphs.json")
	if err != nil {
		return nil, err
	}
	var metrics map[string]map[string][7]int
	if err = json.Unmarshal(meta, &metrics); err != nil {
		return nil, err
	}
	for _, size := range []int{16, 24, 40, 72} {
		source, e := artwork(fmt.Sprintf("glyphs-%d.png", size))
		if e != nil {
			return nil, e
		}
		page, ok := source.(*image.Gray)
		if !ok {
			page = image.NewGray(source.Bounds())
			draw.Draw(page, page.Bounds(), source, source.Bounds().Min, draw.Src)
		}
		g := metrics[strconv.Itoa(size)]
		if len(g) == 0 {
			return nil, fmt.Errorf("missing font metrics")
		}
		c.faces = append(c.faces, atlasFace{size, page, g})
	}
	raw, e := artwork("magnesium.png")
	if e != nil {
		return nil, e
	}
	c.logo = image.NewNRGBA(raw.Bounds())
	draw.Draw(c.logo, c.logo.Bounds(), raw, raw.Bounds().Min, draw.Src)
	c.backdrop()
	c.wall = image.NewRGBA(c.img.Bounds())
	copy(c.wall.Pix, c.img.Pix)
	return c, nil
}

func (c *canvas) box(x, y, w, h float64) image.Rectangle {
	return image.Rect(int(math.Round(x*c.unit)), int(math.Round(y*c.unit)), int(math.Round((x+w)*c.unit)), int(math.Round((y+h)*c.unit))).Intersect(c.img.Bounds())
}
func (c *canvas) fill(x, y, w, h float64, v ink) {
	if w <= 0 || h <= 0 {
		return
	}
	draw.Draw(c.img, c.box(x, y, w, h), image.NewUniform(v), image.Point{}, draw.Src)
}
func (c *canvas) border(x, y, w, h, v float64, col ink) {
	d := math.Max(1/c.unit, v)
	c.fill(x, y, w, d, col)
	c.fill(x, y+h-d, w, d, col)
	c.fill(x, y, d, h, col)
	c.fill(x+w-d, y, d, h, col)
}

func (c *canvas) backdrop() {
	// Exact twelve-column square rhythm of the Magnesium setup artwork.
	cell := c.w / 12
	gridEnd := c.header + (c.h-c.header)*.76
	grid := []string{"112222333444", "122223334445", "223333444455", "122233444455", "112223333444", "111222333444"}
	tones := []ink{{}, {34, 34, 34, 255}, {43, 43, 42, 255}, {54, 54, 53, 255}, {65, 65, 64, 255}, {76, 76, 74, 255}}
	c.fill(0, 0, c.w, c.h, fieldInk)
	for py := int(math.Round(c.header * c.unit)); py < c.img.Bounds().Dy(); py++ {
		y := float64(py) / c.unit
		strength := math.Max(0, math.Min(1, (y-c.header)/(c.h-c.header)))
		shade := uint8(47 - 24*strength)
		draw.Draw(c.img, image.Rect(0, py, c.img.Bounds().Dx(), py+1), image.NewUniform(ink{shade, shade, shade, 255}), image.Point{}, draw.Src)
	}
	for r, line := range grid {
		y := c.header + float64(r)*cell
		if y >= gridEnd {
			break
		}
		for col, t := range line {
			v := tones[int(t-'0')]
			fade := .30 * math.Max(0, 1-(float64(col)+.5)/8)
			blend := func(k uint8) uint8 { return uint8(float64(k)*(1-fade) + 23*fade) }
			c.fill(float64(col)*cell, y, cell, math.Min(cell, gridEnd-y), ink{blend(v.R), blend(v.G), blend(v.B), 255})
		}
	}
	c.fill(0, 0, c.w, c.header, snow)
	c.fill(0, c.header-1/c.unit, c.w, 1/c.unit, ink{215, 215, 215, 255})
}

func (c *canvas) face(size float64) *atlasFace {
	physical := size * c.unit
	for i := range c.faces {
		if float64(c.faces[i].size) >= physical*.88 {
			return &c.faces[i]
		}
	}
	return &c.faces[len(c.faces)-1]
}
func (f *atlasFace) glyph(r rune) [7]int {
	if g, ok := f.glyphs[string(r)]; ok {
		return g
	}
	return f.glyphs["?"]
}
func (c *canvas) width(text string, size float64) float64 {
	f := c.face(size)
	sum := 0
	for _, r := range text {
		sum += f.glyph(r)[6]
	}
	return float64(sum) * size / float64(f.size) / 64
}

// The embedded grayscale atlas is derived from the release's sans face at four physical sizes.
// Bilinear coverage keeps the form crisp on a fractional-scale display.
func (c *canvas) text(text string, x, y, size float64, col ink) {
	f := c.face(size)
	sc := c.unit * size / float64(f.size)
	pen := x * c.unit
	base := (y + size*.80) * c.unit
	for _, r := range text {
		g := f.glyph(r)
		px := pen + float64(g[4])*sc
		py := base + float64(g[5])*sc
		pen += float64(g[6]) * sc / 64
		if g[2] == 0 || g[3] == 0 {
			continue
		}
		b := image.Rect(int(math.Floor(px)), int(math.Floor(py)), int(math.Ceil(px+float64(g[2])*sc)), int(math.Ceil(py+float64(g[3])*sc))).Intersect(c.img.Bounds())
		for yy := b.Min.Y; yy < b.Max.Y; yy++ {
			sy := (float64(yy)+.5-py)/sc - .5
			j := int(math.Floor(sy))
			fy := sy - float64(j)
			offset := c.img.PixOffset(b.Min.X, yy)
			sample := func(i, j int) float64 {
				if i < 0 || j < 0 || i >= g[2] || j >= g[3] {
					return 0
				}
				return float64(f.page.Pix[(g[1]+j)*f.page.Stride+g[0]+i])
			}
			for xx := b.Min.X; xx < b.Max.X; xx++ {
				sx := (float64(xx)+.5-px)/sc - .5
				i := int(math.Floor(sx))
				fx := sx - float64(i)
				a := int((sample(i, j)*(1-fx)+sample(i+1, j)*fx)*(1-fy) + (sample(i, j+1)*(1-fx)+sample(i+1, j+1)*fx)*fy + .5)
				if a > 0 {
					p := c.img.Pix[offset : offset+3]
					p[0] = uint8((int(col.R)*a + int(p[0])*(255-a) + 127) / 255)
					p[1] = uint8((int(col.G)*a + int(p[1])*(255-a) + 127) / 255)
					p[2] = uint8((int(col.B)*a + int(p[2])*(255-a) + 127) / 255)
				}
				offset += 4
			}
		}
	}
}

func (c *canvas) fit(text string, size, maxW float64) string {
	if c.width(text, size) <= maxW {
		return text
	}
	chars := []rune(text)
	n := len(chars)
	for n > 0 && c.width(string(chars[:n])+"…", size) > maxW {
		n--
	}
	return string(chars[:n]) + "…"
}
func (c *canvas) para(text string, x, y, size, maxWidth float64, col ink, maxLines int) float64 {
	words := strings.Fields(text)
	line := ""
	lines := 0
	for i, word := range words {
		next := word
		if line != "" {
			next = line + " " + word
		}
		if line != "" && c.width(next, size) > maxWidth {
			lines++
			if lines >= maxLines {
				c.text(c.fit(line+" "+strings.Join(words[i:], " "), size, maxWidth), x, y, size, col)
				return y + size*1.45
			}
			c.text(line, x, y, size, col)
			y += size * 1.45
			line = word
		} else {
			line = next
		}
	}
	if line != "" {
		c.text(c.fit(line, size, maxWidth), x, y, size, col)
		y += size * 1.45
	}
	return y
}

var stageHeads = []string{"Region", "Network", "Display", "Account", "Storage", "Review"}
var pageTitles = []string{"Region & keyboard", "Network", "Display", "Your account", "Destination disk", "Review installation"}
var pageCopy = []string{
	"Set your keyboard layout, regional format and local time.",
	"Choose the wired adapter. Debian will configure DHCP and connect to the package mirror.",
	"Choose the scale for Magnesium. Automatic scaling follows your display.",
	"Create the user account you will use to unlock Magnesium and administer this installation.",
	"Choose the disk for OS2121. The review screen names the disk before you erase it.",
	"Review the destination and type ERASE to authorize replacing the contents of that disk.",
}

func (c *canvas) top(s *wizard) {
	pad := c.w * .0275
	c.text("OS2121", pad, (c.header-21)/2, 21, coal)
	x := pad + c.width("OS2121", 21) + c.w*.038
	c.text("Install", x, (c.header-14)/2, 14, coal)
	if s.mode == "setup" && !s.advanced {
		x += c.width("Install", 14) + c.w*.038
		for i, name := range stageHeads {
			shade := ink{81, 81, 79, 255}
			w := c.width(name, 14)
			if s.page == i {
				shade = coal
				c.fill(x, c.header*.80, w, 2, coal)
			}
			c.text(name, x, (c.header-14)/2, 14, shade)
			x += w + math.Min(32, c.w*.020)
		}
	} else {
		c.fill(x, c.header*.80, c.width("Install", 14), 2, coal)
	}
	c.text(s.clock, c.w-pad-c.width(s.clock, 14), (c.header-14)/2, 14, coal)
}

func (c *canvas) iconLogo() {
	b := c.logo.Bounds()
	ax, ay := c.w*.4205, c.header+(c.h-c.header)*.126
	aw, ah := c.w*.477, (c.h-c.header)*.693
	scale := math.Min(aw/float64(b.Dx()), ah/float64(b.Dy()))
	w, h := float64(b.Dx())*scale, float64(b.Dy())*scale
	r := c.box(ax+(aw-w)/2, ay+(ah-h)/2, w, h)
	if r.Empty() {
		return
	}
	for y := r.Min.Y; y < r.Max.Y; y++ {
		sy := b.Min.Y + (y-r.Min.Y)*b.Dy()/r.Dy()
		for x := r.Min.X; x < r.Max.X; x++ {
			sx := b.Min.X + (x-r.Min.X)*b.Dx()/r.Dx()
			k := c.logo.PixOffset(sx, sy)
			a := int(c.logo.Pix[k+3])
			if a == 0 {
				continue
			}
			p := c.img.PixOffset(x, y)
			for j := 0; j < 3; j++ {
				c.img.Pix[p+j] = uint8((int(c.logo.Pix[k+j])*a + int(c.img.Pix[p+j])*(255-a) + 127) / 255)
			}
		}
	}
}
func (c *canvas) heading(label, title, copy string, x, y, maxWidth float64) float64 {
	c.text(label, x, y, 14, mutedInk)
	y = c.para(title, x, y+32, 36, maxWidth, chalk, 3) + 8
	return c.para(copy, x, y, 16, maxWidth, mutedInk, 5)
}

func (c *canvas) button(s *wizard, ctl control, x, y, maxW float64) float64 {
	full := ctl.label
	if full == "" {
		full = ctl.value
	}
	w := math.Min(maxW, math.Max(64, c.width(full, 16)+34))
	name := c.fit(full, 16, w-20)
	main := ctl.kind == "main"
	active := ctl.id == s.focus
	if main {
		c.fill(x, y, w, 42, magnesium)
	} else if active {
		c.fill(x, y, w, 42, fieldInk)
	}
	col := chalk
	if main {
		col = coal
	}
	c.text(name, x+(w-c.width(name, 16))/2, y+13, 16, col)
	if !main && !active {
		c.fill(x+(w-c.width(name, 16))/2, y+31, c.width(name, 16), 1, chalk)
	}
	if active {
		c.border(x-4, y-4, w+8, 50, 1.5, magnesium)
	}
	s.boxes[ctl.id] = c.box(x, y, w, 42)
	return w
}

func (c *canvas) setup(s *wizard, items []control) {
	page := s.page
	if page < 0 || page >= len(pageTitles) {
		return
	}
	lx := c.w * .0735
	rx := c.w * .467
	rw := math.Min(745, c.w*.44)
	y0 := c.header + math.Min(118, c.h*.119)
	c.heading("Magnesium installer", pageTitles[page], pageCopy[page], lx, y0, math.Min(360, rx-lx-c.w*.063))
	var buttons []control
	rows := 0
	for _, el := range items {
		if el.kind != "main" && el.kind != "back" {
			rows++
		}
	}
	step := math.Min(61, math.Max(40, (c.h-y0-192)/float64(max(1, rows))))
	y := y0 - 5
	for _, el := range items {
		if el.kind == "back" || el.kind == "main" {
			buttons = append(buttons, el)
			continue
		}
		if el.kind == "action" {
			c.button(s, el, rx, y+5, rw)
			y += step
			continue
		}
		labelW := rw * .39
		c.text(c.fit(el.label, 16, labelW-14), rx, y+(step-16)/2, 16, mutedInk)
		vx := rx + labelW
		vw := rw - labelW
		focus := el.id == s.focus
		dx := vx + 9
		available := vw - 18.0
		col := chalk
		val := el.value
		switch el.kind {
		case "text", "password":
			c.fill(vx, y+6, vw, step-13, fieldInk)
			c.border(vx, y+6, vw, step-13, 1, rule)
			if val == "" {
				val = "Type here"
				col = mutedInk
			}
		case "select":
			available -= 34
			c.text("←", vx+vw-32, y+(step-15)/2, 15, mutedInk)
			c.text("→", vx+vw-17, y+(step-15)/2, 15, mutedInk)
		}
		if el.kind != "info" {
			s.boxes[el.id] = c.box(rx, y, rw, step-1)
			if focus {
				c.border(vx-2, y+4, vw+4, step-9, 1.5, magnesium)
			}
		}
		if el.kind == "text" || el.kind == "password" {
			if focus && c.width(val, 16) > available {
				chars := []rune(val)
				for len(chars) > 0 && c.width("…"+string(chars), 16) > available {
					chars = chars[1:]
				}
				val = "…" + string(chars)
			}
		}
		c.text(c.fit(val, 16, available), dx, y+(step-16)/2, 16, col)
		c.fill(rx, y+step-1, rw, 1, rule)
		y += step
	}
	x := rx
	y += 23
	for _, el := range buttons {
		x += c.button(s, el, x, y, rx+rw-x) + 24
	}
	if s.message != "" {
		c.para(s.message, rx, y+58, 15, rw, alertInk, 3)
	}
	c.hint("Tab  Move     ←  →  Change option     Enter  Select     Esc  Advanced installer")
}
func (c *canvas) hint(text string) {
	x := c.w * .0275
	y := c.h - 40
	c.fill(x, y-12, c.w-2*x, 1, rule)
	c.text(text, x, y, 13, mutedInk)
}

// Keep the answer and actions beside the Debian text so lengthy questions
// cannot push a required response below the display.
func (c *canvas) installationQuestion(s *wizard, items []control, top float64) {
	x := c.w * .0735
	right := c.w * .565
	w := math.Min(650, c.w-x-right)
	reading := right - x - c.w*.068
	q := s.question
	title := "Installer question"
	body := ""
	if q != nil {
		if q.title != "" {
			title = q.title
		}
		body = q.description
	}
	c.text("Magnesium installer", x, top, 14, mutedInk)
	textY := c.para(title, x, top+32, 31, reading, chalk, 4) + 13
	lines := max(1, int((c.h-72-textY)/(16*1.45)))
	c.para(body, x, textY, 16, reading, mutedInk, lines)

	y := top
	var buttons []control
	for _, el := range items {
		switch el.kind {
		case "select":
			c.text(el.label, right, y, 15, mutedInk)
			y += 29
			// Reserve an independent, visible previous target. The value and
			// next arrow advance the choice. All boxes use physical pixels.
			const arrowWidth = 43
			lineWidth := w - 2*arrowWidth - 12
			boxH := 79.0
			c.fill(right, y, w, boxH, fieldInk)
			c.border(right, y, w, boxH, 1, rule)
			if s.focus == el.id {
				c.border(right-3, y-3, w+6, boxH+6, 1.5, magnesium)
			}
			c.text("←", right+14, y+(boxH-16)/2, 16, mutedInk)
			c.text("→", right+w-arrowWidth+13, y+(boxH-16)/2, 16, mutedInk)
			c.fill(right+arrowWidth, y+13, 1, boxH-26, rule)
			c.fill(right+w-arrowWidth, y+13, 1, boxH-26, rule)
			valueY := y + 8
			if c.width(el.value, 16) <= lineWidth {
				valueY = y + (boxH-16)/2
			}
			c.para(el.value, right+arrowWidth+7, valueY, 16, lineWidth, chalk, 3)
			s.boxes["answer-prev"] = c.box(right, y, arrowWidth, boxH)
			s.boxes[el.id] = c.box(right+arrowWidth, y, w-arrowWidth, boxH)
			y += boxH + 24
		case "text", "password":
			c.text(el.label, right, y, 15, mutedInk)
			y += 29
			c.fill(right, y, w, 48, fieldInk)
			c.border(right, y, w, 48, 1, rule)
			if s.focus == el.id {
				c.border(right-3, y-3, w+6, 54, 1.5, magnesium)
			}
			value, col := el.value, chalk
			if value == "" {
				value, col = "Type here", mutedInk
			} else {
				// Text input appends at the end. Keep the insertion point in view.
				if c.width(value, 17) > w-26 {
					f := c.face(17)
					room := w - 26 - c.width("…", 17)
					runes := []rune(value)
					start := len(runes)
					for start > 0 {
						room -= float64(f.glyph(runes[start-1])[6]) * 17 / 64 / float64(f.size)
						if room < 0 {
							break
						}
						start--
					}
					value = "…" + string(runes[start:])
				}
			}
			c.text(value, right+12, y+16, 17, col)
			s.boxes[el.id] = c.box(right, y, w, 48)
			y += 72
		default:
			buttons = append(buttons, el)
		}
	}
	for _, el := range buttons {
		c.button(s, el, right, y, w)
		y += 56
	}
	if s.message != "" {
		c.para(s.message, right, y+4, 15, w, alertInk, 4)
	}
	hint := "Tab  Move     Enter  Select     Esc  Open installer console"
	if q != nil && (q.kind == "select" || q.kind == "boolean") {
		hint = "Tab  Move     ←  →  Change choice     Enter  Select     Esc  Open installer console"
	}
	c.hint(hint)
}

func (c *canvas) showProgress(s *wizard, items []control) {
	lx := c.w * .0735
	y := c.header + math.Min(120, c.h*.122)
	switch s.phase {
	case "question":
		c.installationQuestion(s, items, y)
	case "complete":
		c.iconLogo()
		lx = c.w * .1185
		y = c.header + c.h*.139
		c.heading("Installation complete", "Ready to restart.", "Restart to open your first workspace.", lx, y, c.w*.29)
		by := y + 151
		if s.progressText != "" {
			by = c.para(s.progressText, lx, by, 15, c.w*.28, mutedInk, 3) + 18
		}
		for _, el := range items {
			c.button(s, el, lx, by, c.w*.28)
			by += 55
		}
	case "error", "manual":
		title, note := "Installation needs attention", "Open the Debian installer for the next step."
		if s.phase == "manual" {
			title, note = "Continue in the installer console", "Debian needs a response to continue installation."
		}
		y = c.heading("Magnesium installer", title, note, lx, y, c.w*.62) + 29
		if s.progressText != "" {
			y = c.para(s.progressText, lx, y, 17, c.w*.62, alertInk, 4) + 24
		}
		for _, el := range items {
			c.button(s, el, lx, y, c.w*.55)
			y += 56
		}
		c.hint("Enter  Open installer     Esc  Open installer")
	default:
		y = c.heading("Magnesium installer", "Installing Magnesium", "Keep this machine connected while Debian installs the system.", lx, y, c.w*.58) + 31
		if s.phase == "number" {
			c.text(strconv.Itoa(s.percent)+"%", lx, y, 43, chalk)
			y += 65
			for i := 0; i < 20; i++ {
				tone := rule
				if (i+1)*5 <= s.percent {
					tone = magnesium
				}
				c.fill(lx+float64(i)*13, y, 9, 9, tone)
			}
			y += 32
		}
		c.para(s.progressText, lx, y, 16, c.w*.63, mutedInk, 5)
		c.hint("Esc  Open Debian installer")
	}
}
func (c *canvas) paint(s *wizard, pointer image.Point, visible bool) {
	copy(c.img.Pix, c.wall.Pix)
	s.boxes = make(map[string]image.Rectangle)
	c.top(s)
	items := s.controls()
	if s.mode == "progress" {
		c.showProgress(s, items)
	} else if s.advanced {
		x, y := .0735*c.w, c.header+c.h*.122
		y = c.heading("Magnesium installer", "Open the advanced installer?", "Continue in the Debian installer to configure this machine manually.", x, y, c.w*.53) + 30
		for _, el := range items {
			x += c.button(s, el, x, y, c.w*.32) + 24
		}
		c.hint("Tab  Move     Enter  Select     Esc  Return")
	} else {
		c.setup(s, items)
	}
	if visible {
		// Thin two-tone pointer remains visible on a light menu and on the dark canvas.
		cx, cy := float64(pointer.X)/c.unit, float64(pointer.Y)/c.unit
		for i := 0; i < 17; i++ {
			length := 1 + float64(i)*.59
			c.fill(cx, cy+float64(i), length, 1, coal)
			if i > 1 && length > 2 {
				c.fill(cx+1, cy+float64(i), length-2, 1, snow)
			}
		}
	}
}
