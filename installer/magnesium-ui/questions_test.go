package main

import (
	"image"
	"os"
	"path/filepath"
	"testing"
)

func fixture(t *testing.T, kind, body string) *wizard {
	t.Helper()
	d := t.TempDir()
	s := &wizard{mode: "progress", phase: "working", statusPath: filepath.Join(d, "status"), boxes: map[string]image.Rectangle{}, values: map[string]string{}}
	for path, value := range map[string]string{"status": "question\t731-1\n", "question": "731-1\n" + kind + "\nInstall boot loader?\nDebian needs your input.\n" + body} {
		if err := os.WriteFile(filepath.Join(d, path), []byte(value), 0600); err != nil {
			t.Fatal(err)
		}
	}
	if !s.progress() || s.phase != "question" {
		t.Fatal("question not loaded", s.phase)
	}
	return s
}
func TestAnswerSelectedFromVisibleButton(t *testing.T) {
	s := fixture(t, "select", "-1\nContinue\nSkip\n")
	if err := s.submitQuestion(); err == nil {
		t.Fatal("no selected choice should require an answer")
	}
	c, err := newCanvas(960, 540)
	if err != nil {
		t.Fatal(err)
	}
	c.paint(s, image.Point{}, false)
	tap := func(id string) int {
		r := s.boxes[id]
		if r.Empty() {
			t.Fatal("missing physical hitbox", id)
		}
		return s.tap(r.Min.Add(image.Pt(r.Dx()/2, r.Dy()/2)))
	}
	tap("answer")
	if s.question.response != "0" {
		t.Fatal("first choice not selected")
	}
	tap("answer-prev")
	if s.question.response != "1" {
		t.Fatal("left arrow did not select previous option")
	}
	if result := tap("submit"); result != -1 || !s.question.submitted {
		t.Fatal("click did not submit")
	}
	path := filepath.Join(filepath.Dir(s.statusPath), "answer")
	data, err := os.ReadFile(path)
	if err != nil || string(data) != "731-1\n1\n" {
		t.Fatalf("wrong reply %q %v", data, err)
	}
	info, err := os.Stat(path)
	if err != nil || info.Mode().Perm() != 0600 {
		t.Fatal("answer not private")
	}
	if s.progress() {
		t.Fatal("same token should preserve submitted state")
	}
	if len(s.controls()) > 0 {
		t.Fatal("repeated tap must not answer another control")
	}
}
func TestNotesPasswordsAndStalePrompt(t *testing.T) {
	s := fixture(t, "note", "\n")
	if result := s.handle(input{kind: "enter"}); result != -1 || !s.question.submitted {
		t.Fatal("note acknowledgement failed")
	}
	v, err := os.ReadFile(filepath.Join(filepath.Dir(s.statusPath), "answer"))
	if err != nil || string(v) != "731-1\n\n" {
		t.Fatal("invalid note response")
	}
	s = fixture(t, "password", "sensitive-default\n")
	if s.question.response != "" {
		t.Fatal("password default retained")
	}
	s.handle(input{kind: "text", text: "secret"})
	if s.controls()[0].value != "••••••" {
		t.Fatal("visible password")
	}
	s.handle(input{kind: "enter"})
	if s.focus != "submit" {
		t.Fatal("enter did not reach Continue")
	}
	if err = os.WriteFile(s.statusPath, []byte("question\t731-2\n"), 0600); err != nil {
		t.Fatal(err)
	}
	if err = s.submitQuestion(); err == nil {
		t.Fatal("stale password was accepted")
	}
	if _, err = os.Stat(filepath.Join(filepath.Dir(s.statusPath), "answer")); !os.IsNotExist(err) {
		t.Fatal("stale answer written")
	}
}
func TestActualErrorConsoleKeyboardAndPointer(t *testing.T) {
	for _, phase := range []string{"error", "manual"} {
		s := &wizard{mode: "progress", phase: phase, progressText: "Debian requires the advanced form", boxes: map[string]image.Rectangle{}}
		c, err := newCanvas(1920, 1080)
		if err != nil {
			t.Fatal(err)
		}
		c.paint(s, image.Point{}, false)
		r := s.boxes["native"]
		if r.Empty() {
			t.Fatal(phase, "console button is missing")
		}
		if result := s.tap(r.Min.Add(image.Pt(4, 4))); result != 2 {
			t.Fatal(phase, "native pointer did not hand off")
		}
		s.focus = ""
		if s.handle(input{kind: "enter"}) != 2 || s.handle(input{kind: "escape"}) != 2 {
			t.Fatal(phase, "keyboard fallback failed")
		}
	}
}
