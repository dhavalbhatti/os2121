package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

// Debian's frontend remains the owner of the question, validates its answer
// and resumes installation. The UI only persists an answer to the active token.
type debQuestion struct {
	token, kind, title, description string
	choices                         []string
	response                        string
	submitted                       bool
}

func readQuestion(path, token string) (*debQuestion, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	const limit = 512 << 10
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil {
		return nil, err
	}
	if len(b) > limit {
		return nil, errors.New("Debian requested a larger form")
	}
	b = bytes.TrimSuffix(b, []byte("\n"))
	lines := strings.Split(string(b), "\n")
	if token == "" || len(lines) < 5 || lines[0] != token {
		return nil, errors.New("the Debian question has changed")
	}
	q := &debQuestion{token: token, kind: lines[1], title: printable(lines[2]), description: printable(lines[3]), response: lines[4]}
	switch q.kind {
	case "select":
		for _, s := range lines[5:] {
			q.choices = append(q.choices, printable(s))
		}
		if len(q.choices) == 0 {
			return nil, errors.New("Debian did not provide a list of options")
		}
		if i, e := strconv.Atoi(q.response); e != nil || i < 0 || i >= len(q.choices) {
			q.response = "-1"
		}
	case "boolean":
		if q.response != "true" {
			q.response = "false"
		}
	case "string":
	case "password", "note", "error":
		q.response = ""
	default:
		return nil, errors.New("Debian requested an advanced form")
	}
	if q.title == "" {
		q.title = "Installer question"
	}
	return q, nil
}
func (q *debQuestion) change(step int) {
	switch q.kind {
	case "boolean":
		q.response = strconv.FormatBool(q.response != "true")
	case "select":
		i, _ := strconv.Atoi(q.response)
		l := len(q.choices)
		if l > 0 {
			if i < 0 && step < 0 {
				i = 0
			}
			q.response = strconv.Itoa((i + l + step) % l)
		}
	}
}
func (q *debQuestion) controls() []control {
	if q.submitted {
		return nil
	}
	var list []control
	switch q.kind {
	case "boolean":
		value := "No"
		if q.response == "true" {
			value = "Yes"
		}
		list = append(list, control{"answer", "Answer", value, "select"})
	case "select":
		i, _ := strconv.Atoi(q.response)
		value := "Choose an option"
		if i >= 0 && i < len(q.choices) {
			value = q.choices[i]
		}
		list = append(list, control{"answer", "Selection", value, "select"})
	case "string":
		list = append(list, control{"answer", "Answer", q.response, "text"})
	case "password":
		list = append(list, control{"answer", "Password", strings.Repeat("•", min(24, utf8.RuneCountInString(q.response))), "password"})
	}
	return append(list, control{"submit", "Continue", "", "main"}, control{"native", "Open installer console", "", "back"})
}
func (s *wizard) submitQuestion() error {
	q := s.question
	if q == nil || q.submitted {
		return nil
	}
	if q.kind == "select" && q.response == "-1" {
		s.focus = "answer"
		return errors.New("Choose one of the available options before continuing.")
	}
	if smallFile(s.statusPath) != "question\t"+q.token {
		return errors.New("The installer question changed. Review the current question.")
	}
	dir := filepath.Dir(s.statusPath)
	f, err := os.CreateTemp(dir, ".answer-")
	if err != nil {
		return fmt.Errorf("The answer could not be saved. Open the installer console.")
	}
	defer os.Remove(f.Name())
	_, err = f.WriteString(q.token + "\n" + q.response + "\n")
	closeErr := f.Close()
	if err == nil {
		err = closeErr
	}
	if err == nil {
		err = os.Rename(f.Name(), filepath.Join(dir, "answer"))
	}
	if err != nil {
		return errors.New("The answer could not be saved. Open the installer console.")
	}
	q.submitted = true
	if q.kind == "password" {
		q.response = ""
	}
	s.message = "Answer sent to the Debian installer."
	s.firstFocus()
	return nil
}
func (s *wizard) editAnswer(e input) {
	q := s.question
	if q == nil || q.submitted || s.focus != "answer" {
		return
	}
	if q.kind == "select" || q.kind == "boolean" {
		switch e.kind {
		case "left":
			q.change(-1)
		case "right":
			q.change(1)
		}
		return
	}
	if q.kind != "string" && q.kind != "password" {
		return
	}
	switch e.kind {
	case "text":
		if len(q.response)+len(e.text) <= 4096 && strings.IndexFunc(e.text, func(r rune) bool { return !unicode.IsPrint(r) }) < 0 {
			q.response += e.text
		}
	case "clear":
		q.response = ""
	case "backspace":
		_, n := utf8.DecodeLastRuneInString(q.response)
		q.response = q.response[:len(q.response)-n]
	}
}
