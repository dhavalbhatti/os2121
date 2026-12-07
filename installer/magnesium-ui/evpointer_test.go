package main

import "testing"

func TestTabletClickBeforeMotionUsesSampledAxes(t *testing.T) {
	p := pointerReport{width: 2049, height: 1025, absolute: true,
		x: axisRange{min: -100, max: 100, value: 0}, y: axisRange{min: 50, max: 250, value: 200}}
	if _, emit := p.process(evKey, btnLeft, 1); emit {
		t.Fatal("click delivered ahead of SYN_REPORT")
	}
	event, emit := p.process(evSync, synReport, 0)
	if !emit || !event.click || !event.absolute || event.dx != 1024 || event.dy != 768 {
		t.Fatalf("unexpected click: %+v", event)
	}
	if _, emit = p.process(evSync, synReport, 0); emit {
		t.Fatal("duplicate click")
	}
}

func TestTabletPositionAndTouchShareOneReport(t *testing.T) {
	p := pointerReport{width: 1280, height: 720, absolute: true, x: axisRange{min: 1, max: 1000}, y: axisRange{min: 10, max: 200}}
	p.process(evAbs, 0, 1100)
	p.process(evAbs, 1, -40)
	p.process(evKey, btnTouch, 1)
	p.process(evKey, btnLeft, 1)
	e, ok := p.process(evSync, synReport, 0)
	if !ok || !e.click || e.dx != 1279 || e.dy != 0 {
		t.Fatalf("click coordinates %+v", e)
	}
	p.process(evKey, btnLeft, 0)
	p.process(evKey, btnLeft, 1)
	if _, ok = p.process(evSync, synReport, 0); ok {
		t.Fatal("same touch delivered a second click")
	}
	p.process(evKey, btnLeft, 0)
	p.process(evKey, btnTouch, 0)
	p.process(evSync, synReport, 0)
	p.process(evKey, btnTouch, 1)
	e, ok = p.process(evSync, synReport, 0)
	if !ok || !e.click {
		t.Fatal("subsequent touch missing")
	}
}

func TestRelativeMotionAggregatesUntilSync(t *testing.T) {
	p := pointerReport{}
	p.process(evRel, 0, 6)
	p.process(evRel, 1, 9)
	p.process(evRel, 0, -2)
	p.process(evKey, btnLeft, 1)
	p.process(evKey, btnLeft, 0)
	e, ok := p.process(evSync, synReport, 0)
	if !ok || e.absolute || !e.click || e.dx != 4 || e.dy != 9 {
		t.Fatalf("unexpected relative packet: %+v", e)
	}
	if _, ok = p.process(evSync, synReport, 0); ok {
		t.Fatal("old relative motion emitted twice")
	}
}

func TestLostInputDoesNotReplayClicks(t *testing.T) {
	p := pointerReport{}
	p.process(evRel, 0, 20)
	p.process(evKey, btnLeft, 1)
	p.process(evSync, synDropped, 0)
	p.process(evKey, btnLeft, 0)
	if _, ok := p.process(evSync, synReport, 0); ok || !p.dropped {
		t.Fatal("lost packet delivered as user input")
	}
}

func TestFallbackMouseClickAndSignedMovement(t *testing.T) {
	output := make(chan input, 3)
	p := nativePointer{legacy: true}
	for _, b := range []byte{0, 0x19, 0xf0, 7, 0x09, 0, 0} {
		p.legacyInput(b, output)
	}
	if len(output) != 1 {
		t.Fatalf("expected one click, got %d", len(output))
	}
	e := <-output
	if e.absolute || !e.click || e.dx != -16 || e.dy != -7 {
		t.Fatalf("unexpected PS/2 event: %+v", e)
	}
}

func TestInputSourcePreference(t *testing.T) {
	var none *nativePointer
	legacy := &nativePointer{legacy: true}
	rel := &nativePointer{}
	abs := &nativePointer{report: pointerReport{absolute: true}}
	if !(none.priority() < legacy.priority() && legacy.priority() < rel.priority() && rel.priority() < abs.priority()) {
		t.Fatal("source preference changed")
	}
}
