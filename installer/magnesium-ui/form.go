package main

import (
	"bufio"
	"fmt"
	"image"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

type option struct{ key, label string }
type device struct{ path, capacity, model string }
type adapter struct{ name, label, state string }
type control struct{ id, label, value, kind string }
type wizard struct {
	mode, answers, disksPath, statusPath       string
	page                                       int
	focus, message, clock, phase, progressText string
	percent                                    int
	advanced                                   bool
	boxes                                      map[string]image.Rectangle
	values                                     map[string]string
	disks                                      []device
	links                                      []adapter
	lastFocus                                  string
	question                                   *debQuestion
}

var pickers = map[string][]option{
	"locale":   {{"en_US.UTF-8", "English (United States)"}, {"en_GB.UTF-8", "English (United Kingdom)"}, {"en_IN.UTF-8", "English (India)"}, {"en_AU.UTF-8", "English (Australia)"}},
	"keyboard": {{"us", "US"}, {"us-intl", "US International"}, {"gb", "UK"}, {"in", "English (India)"}},
	"zone":     {{"UTC", "UTC"}, {"Asia/Kolkata", "Asia/Kolkata"}, {"Europe/London", "Europe/London"}, {"America/New_York", "America/New_York"}, {"America/Los_Angeles", "America/Los_Angeles"}, {"Australia/Sydney", "Australia/Sydney"}},
	"scale":    {{"auto", "Automatic"}, {"1", "100%"}, {"1.25", "125%"}, {"1.5", "150%"}, {"1.75", "175%"}, {"2", "200%"}},
	"finish":   {{"magnesium", "Magnesium"}, {"storm-matte", "Storm Matte"}, {"magnesium-matte", "Magnesium Matte"}, {"snow", "Snow"}, {"space", "Space"}, {"storm", "Storm"}},
}

func printable(s string) string {
	return strings.TrimSpace(strings.Map(func(r rune) rune {
		if unicode.IsPrint(r) {
			return r
		}
		return ' '
	}, s))
}
func smallFile(path string) string {
	b, e := os.ReadFile(path)
	if e != nil {
		return ""
	}
	if len(b) > 4096 {
		b = b[:4096]
	}
	return strings.TrimSpace(string(b))
}
func (s *wizard) loadDisks() {
	s.disks = nil
	f, e := os.Open(s.disksPath)
	if e != nil {
		s.values["disk"] = ""
		return
	}
	defer f.Close()
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		p := strings.SplitN(sc.Text(), "\t", 3)
		if len(p) != 3 || !strings.HasPrefix(p[0], "/dev/") || filepath.Clean(p[0]) != p[0] {
			continue
		}
		s.disks = append(s.disks, device{p[0], printable(p[1]), printable(p[2])})
	}
	if s.disk().path == "" {
		s.values["disk"] = ""
		if len(s.disks) > 0 {
			s.values["disk"] = s.disks[0].path
		}
	}
}
func (s *wizard) disk() device {
	for _, d := range s.disks {
		if d.path == s.values["disk"] {
			return d
		}
	}
	return device{}
}
func (s *wizard) loadLinks() {
	s.links = nil
	entries, _ := os.ReadDir("/sys/class/net")
	for _, d := range entries {
		name := d.Name()
		base := "/sys/class/net/" + name
		if name == "lo" || smallFile(base+"/type") != "1" {
			continue
		}
		if _, err := os.Stat(base + "/wireless"); err == nil {
			continue
		}
		state := "Link status pending"
		switch smallFile(base + "/carrier") {
		case "1":
			state = "Cable connected"
		case "0":
			state = "No carrier"
		}
		it, err := net.InterfaceByName(name)
		if err == nil {
			if addrs, e := it.Addrs(); e == nil {
				for _, a := range addrs {
					ip, _, e := net.ParseCIDR(a.String())
					if e == nil && ip.To4() != nil {
						state = "IPv4 " + ip.String()
						break
					}
				}
			}
		}
		s.links = append(s.links, adapter{name, name, state})
	}
	if len(s.links) == 0 {
		s.values["interface"] = ""
		return
	}
	for _, a := range s.links {
		if a.name == s.values["interface"] {
			return
		}
	}
	s.values["interface"] = s.links[0].name
}
func (s *wizard) options(id string) []option {
	if id == "disk" {
		r := []option{}
		for _, d := range s.disks {
			r = append(r, option{d.path, d.path})
		}
		return r
	}
	if id == "interface" {
		r := []option{}
		for _, a := range s.links {
			r = append(r, option{a.name, a.label})
		}
		return r
	}
	return pickers[id]
}
func (s *wizard) label(id string) string {
	for _, v := range s.options(id) {
		if s.values[id] == v.key {
			return v.label
		}
	}
	return "None detected"
}
func (s *wizard) cycle(id string, by int) {
	opts := s.options(id)
	if len(opts) == 0 {
		return
	}
	i := 0
	for j, o := range opts {
		if o.key == s.values[id] {
			i = j
			break
		}
	}
	s.values[id] = opts[(i+len(opts)+by)%len(opts)].key
	if id == "disk" {
		s.values["erase"] = ""
	}
	s.message = ""
}
func (s *wizard) controls() []control {
	if s.mode == "progress" {
		switch s.phase {
		case "complete":
			return []control{{"restart", "Restart now", "", "main"}}
		case "question":
			if s.question != nil {
				return s.question.controls()
			}
			return nil
		case "error", "manual":
			return []control{{"native", "Open installer console", "", "main"}}
		default:
			return nil
		}
	}
	if s.advanced {
		return []control{{"stay", "Continue setup", "", "main"}, {"advanced", "Open advanced installer", "", "back"}}
	}
	c := []control{}
	pick := func(id, label string) { c = append(c, control{id, label, s.label(id), "select"}) }
	info := func(id, label, value string) { c = append(c, control{id, label, value, "info"}) }
	field := func(id, label string, private bool) {
		v := s.values[id]
		kind := "text"
		if private {
			kind = "password"
			v = strings.Repeat("•", min(24, utf8.RuneCountInString(v)))
		}
		c = append(c, control{id, label, v, kind})
	}
	action := func(id, label string) { c = append(c, control{id, label, "", "action"}) }
	switch s.page {
	case 0:
		pick("locale", "Regional format")
		pick("keyboard", "Keyboard")
		pick("zone", "Time zone")
	case 1:
		info("network", "Connection", "Automatic Ethernet (DHCP)")
		pick("interface", "Adapter")
		status := "No wired adapter detected"
		for _, a := range s.links {
			if a.name == s.values["interface"] {
				status = a.state
			}
		}
		info("carrier", "Link", status)
		action("refresh", "Refresh adapters")
	case 2:
		pick("scale", "Display scale")
		pick("finish", "Desktop finish")
	case 3:
		field("fullname", "Display name", false)
		field("username", "Account name", false)
		field("password", "Password", true)
		field("confirm", "Confirm password", true)
	case 4:
		d := s.disk()
		pick("disk", "Destination device")
		info("model", "Model", d.model)
		info("capacity", "Capacity", d.capacity)
		info("layout", "Disk layout", "EFI and Linux system volume")
		action("refresh", "Rescan disks")
	case 5:
		d := s.disk()
		info("desktop", "Desktop", "OS2121 Magnesium")
		info("target", "Erase destination", d.path+" · "+d.capacity+" · "+d.model)
		info("summary", "Account", s.values["username"]+" · "+s.values["zone"])
		info("settings", "Display", s.label("finish")+" · "+s.label("scale"))
		field("erase", "Type ERASE", false)
	}
	if s.page > 0 {
		c = append(c, control{"back", "Back", "", "back"})
	}
	label := "Continue"
	if s.page == 5 {
		label = "Erase " + s.values["disk"] + " and install"
	}
	return append(c, control{"next", label, "", "main"})
}
func (s *wizard) focusable() []control {
	all := s.controls()
	r := make([]control, 0, len(all))
	for _, c := range all {
		if c.kind != "info" {
			r = append(r, c)
		}
	}
	return r
}
func (s *wizard) firstFocus() {
	rows := s.focusable()
	s.focus = ""
	if len(rows) > 0 {
		s.focus = rows[0].id
	}
}
func (s *wizard) moveFocus(by int) {
	list := s.focusable()
	if len(list) == 0 {
		return
	}
	for i, c := range list {
		if c.id == s.focus {
			s.focus = list[(i+len(list)+by)%len(list)].id
			return
		}
	}
	s.firstFocus()
}

var usernameRe = regexp.MustCompile("^[a-z][a-z0-9-]{0,31}$")

const reserved = "root admin administrator daemon bin sys sync games man lp mail news uucp proxy www-data backup list irc nobody _apt messagebus lightdm gnome-keyring apt sshd pollinate polkitd chrony avahi pulse rtkit nm-openvpn gdm postgres audio video sudo users staff plugdev dialout netdev operator"

func (s *wizard) validate() error {
	v := s.values
	switch s.page {
	case 1:
		if v["interface"] == "" {
			return fmt.Errorf("Connect a virtual network adapter, then refresh")
		}
	case 3:
		n := v["fullname"]
		if strings.TrimSpace(n) == "" || utf8.RuneCountInString(n) > 64 || len(n) > 96 || strings.ContainsAny(n, ":\\") {
			s.focus = "fullname"
			return fmt.Errorf("Enter a display name without a colon or backslash")
		}
		u := v["username"]
		if !usernameRe.MatchString(u) || strings.HasPrefix(u, "systemd-") || slices.Contains(strings.Fields(reserved), u) {
			s.focus = "username"
			return fmt.Errorf("Choose a personal account name starting with a lowercase letter")
		}
		pw := v["password"]
		if utf8.RuneCountInString(pw) < 8 || len(pw) > 512 {
			s.focus = "password"
			return fmt.Errorf("Use a password of at least 8 characters (up to 512 bytes)")
		}
		if pw != v["confirm"] {
			s.focus = "confirm"
			return fmt.Errorf("The passwords differ. Enter the confirmation again")
		}
	case 4:
		if s.disk().path == "" {
			return fmt.Errorf("Select an available disk before continuing")
		}
	case 5:
		if v["erase"] != "ERASE" {
			s.focus = "erase"
			return fmt.Errorf("Type ERASE exactly to confirm erasing the selected disk")
		}
		if s.disk().path == "" {
			return fmt.Errorf("The selected disk is unavailable")
		}
	}
	return nil
}
func (s *wizard) save() error {
	if err := os.MkdirAll(s.answers, 0700); err != nil {
		return err
	}
	if err := os.Chmod(s.answers, 0700); err != nil {
		return err
	}
	remove := func(key string) { _ = os.Remove(filepath.Join(s.answers, key)) }
	remove("confirmDisk")
	defer func() {
		if _, e := os.Stat(filepath.Join(s.answers, "confirmDisk")); e != nil {
			remove("password")
		}
	}()
	keys := []string{"locale", "keyboard", "zone", "network", "interface", "scale", "finish", "fullname", "username", "disk", "password", "confirmDisk"}
	for _, key := range keys {
		value := s.values[key]
		if key == "network" {
			value = "dhcp"
		}
		if key == "confirmDisk" {
			value = s.disk().path
		}
		f, err := os.CreateTemp(s.answers, ".answer-*")
		if err != nil {
			return fmt.Errorf("cannot save installer answers")
		}
		_, err = f.WriteString(value + "\n")
		closeErr := f.Close()
		if err == nil {
			err = closeErr
		}
		if err == nil {
			err = os.Rename(f.Name(), filepath.Join(s.answers, key))
		}
		if err != nil {
			os.Remove(f.Name())
			return fmt.Errorf("cannot save installer answers")
		}
	}
	delete(s.values, "password")
	delete(s.values, "confirm")
	return nil
}
func (s *wizard) action(id string) int {
	if s.mode == "progress" {
		if s.phase == "complete" && id == "restart" {
			return 0
		}
		if (s.phase == "error" || s.phase == "manual" || s.phase == "question") && id == "native" {
			return 2
		}
		if s.phase == "question" && s.question != nil && !s.question.submitted {
			switch id {
			case "submit":
				if err := s.submitQuestion(); err != nil {
					s.message = err.Error()
				}
			case "answer":
				if s.question.kind == "select" || s.question.kind == "boolean" {
					s.question.change(1)
				} else {
					s.moveFocus(1)
				}
			}
		}
		return -1
	}
	switch id {
	case "advanced":
		return 2
	case "stay":
		s.advanced = false
		s.focus = s.lastFocus
		return -1
	case "back":
		if s.page > 0 {
			s.page--
			s.values["erase"] = ""
			s.message = ""
			s.firstFocus()
		}
		return -1
	case "refresh":
		if s.page == 1 {
			s.loadLinks()
			s.message = ""
		} else {
			if err := exec.Command("/os2121/prepare", "disks").Run(); err != nil {
				s.message = "Disk rescan failed. Open the advanced installer for details."
			} else {
				s.message = ""
			}
			s.loadDisks()
			s.values["erase"] = ""
		}
		return -1
	case "next":
		if err := s.validate(); err != nil {
			s.message = err.Error()
			return -1
		}
		if s.page == 5 {
			if err := s.save(); err != nil {
				s.message = err.Error()
				return -1
			}
			return 0
		}
		s.page++
		s.message = ""
		if s.page == 1 {
			s.loadLinks()
		}
		if s.page == 4 {
			s.loadDisks()
		}
		if s.page == 5 {
			s.values["erase"] = ""
		}
		s.firstFocus()
		return -1
	}
	for _, c := range s.controls() {
		if c.id != id {
			continue
		}
		if c.kind == "select" {
			s.cycle(id, 1)
		} else if c.kind == "text" || c.kind == "password" {
			s.moveFocus(1)
		}
		break
	}
	return -1
}
func (s *wizard) handle(e input) int {
	if e.kind == "escape" {
		if s.mode == "progress" {
			return 2
		}
		if s.advanced {
			s.advanced = false
			s.focus = s.lastFocus
		} else {
			s.advanced = true
			s.lastFocus = s.focus
			s.firstFocus()
		}
		return -1
	}
	switch e.kind {
	case "tab", "down":
		s.moveFocus(1)
		return -1
	case "backtab", "up":
		s.moveFocus(-1)
		return -1
	case "enter":
		if s.mode == "progress" {
			if s.phase == "error" || s.phase == "manual" {
				return 2
			}
			if s.phase == "question" && s.focus == "answer" {
				s.focus = "submit"
				return -1
			}
		}
		return s.action(s.focus)
	}
	if s.phase == "question" && s.mode == "progress" && s.focus == "answer" {
		s.editAnswer(e)
		return -1
	}
	var selected control
	for _, c := range s.controls() {
		if c.id == s.focus {
			selected = c
			break
		}
	}
	if selected.kind == "select" {
		if e.kind == "right" {
			s.cycle(s.focus, 1)
		}
		if e.kind == "left" {
			s.cycle(s.focus, -1)
		}
		return -1
	}
	if selected.kind != "text" && selected.kind != "password" {
		if e.kind == "text" && e.text == " " {
			return s.action(s.focus)
		}
		return -1
	}
	value := s.values[s.focus]
	switch e.kind {
	case "text":
		if len(value)+len(e.text) <= 512 && strings.IndexFunc(e.text, func(r rune) bool { return !unicode.IsPrint(r) }) == -1 {
			s.values[s.focus] = value + e.text
		}
		s.message = ""
	case "backspace":
		_, size := utf8.DecodeLastRuneInString(value)
		if size > 0 {
			s.values[s.focus] = value[:len(value)-size]
		}
		s.message = ""
	case "clear":
		s.values[s.focus] = ""
		s.message = ""
	}
	return -1
}
func (s *wizard) progress() bool {
	data := smallFile(s.statusPath)
	if data == "" {
		return false
	}
	p := strings.SplitN(data, "\t", 2)
	if len(p) != 2 {
		return false
	}
	phase := p[0]
	pc := 0
	switch phase {
	case "question":
		token := p[1]
		if s.phase == "question" && s.question != nil && s.question.token == token {
			return false
		}
		q, err := readQuestion(filepath.Join(filepath.Dir(s.statusPath), "question"), token)
		if err != nil { // A subsequent refresh picks up a newly published form after an atomic replacement.
			note := "The installer form could not be opened. Continue in the Debian installer."
			if s.phase == "manual" && s.progressText == note {
				return false
			}
			s.phase, s.progressText, s.message, s.question = "manual", note, "", nil
		} else {
			s.phase, s.question, s.progressText, s.message = "question", q, "", ""
		}
		s.firstFocus()
		return true
	case "working", "error", "complete", "manual":
	default:
		n, err := strconv.Atoi(phase)
		if err != nil || n < 0 || n > 100 {
			return false
		}
		phase = "number"
		pc = n
	}
	message := printable(p[1])
	if phase == s.phase && pc == s.percent && message == s.progressText {
		return false
	}
	s.phase, s.percent, s.progressText = phase, pc, message
	s.question, s.message = nil, ""
	s.firstFocus()
	return true
}
