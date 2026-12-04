package c0testnative

import (
	"bytes"
	"golang.org/x/sys/unix"
	"testing"
)

func TestSealedInputCompleteExtent(t *testing.T) {
	for _, role := range []string{"FD3", "FD4"} {
		t.Run(role, func(t *testing.T) {
			data := []byte("SYNTHETIC-COMPLETE-SEALED-INPUT")
			for _, limit := range []int{len(data) - 1, len(data), len(data) + 1} {
				fd, e := memfd(data)
				if e != nil {
					t.Fatal("sealed input")
				}
				got, e := sealed(fd, limit)
				unix.Close(fd)
				if limit < len(data) {
					if e == nil {
						t.Fatal("oversize accepted")
					}
				} else if e != nil || !bytes.Equal(got, data) {
					t.Fatal("complete bounded input not retained")
				}
			}
		})
	}
}
