package main

import (
	"bytes"
	"strings"
	"testing"
)

func TestSecretPanicCapture(t *testing.T) {
	var b bytes.Buffer
	result := success
	func() { defer finish(&b, &result); panic("SECRET-CANARY-C0TEST-PANIC") }()
	if b.String() != refusal || strings.Contains(b.String(), "SECRET-CANARY") {
		t.Fatal("panic capture leaked or admitted")
	}
}
