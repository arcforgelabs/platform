package main

import (
	"github.com/opentofu/opentofu/internal/c0testnative"
	"golang.org/x/sys/unix"
	"io"
	"log"
	"os"
	"runtime/debug"
	"time"
)

const refusal = "{\"version\":1,\"effective_paths\":false,\"code\":\"REFUSED\"}\n"
const success = "{\"version\":1,\"effective_paths\":true,\"code\":\"EFFECTIVE_PATHS_ONLY\"}\n"

func finish(out io.Writer, result *string) {
	if recover() != nil {
		*result = refusal
	}
	io.WriteString(out, *result)
}
func main() {
	// The fixed parent harness supplies data/config as FD3/4 and result pipe FD5.
	// No flags, env paths, stdin input, callbacks, schemas or caller verdicts.
	var st unix.Stat_t
	if unix.Fstat(5, &st) != nil || st.Mode&unix.S_IFMT != unix.S_IFIFO {
		return
	}
	flags, err := unix.FcntlInt(5, unix.F_GETFL, 0)
	if err != nil || flags&unix.O_ACCMODE != unix.O_WRONLY {
		return
	}
	os.Clearenv()
	out := os.NewFile(5, "fixed-private-result")
	result := refusal
	defer finish(out, &result)
	null, e := unix.Open("/dev/null", unix.O_RDWR, 0)
	if e != nil {
		return
	}
	defer unix.Close(null)
	if unix.Dup2(null, 1) != nil || unix.Dup2(null, 2) != nil {
		return
	}
	log.SetOutput(io.Discard)
	debug.SetTraceback("none")
	debug.SetMemoryLimit(384 << 20)
	debug.SetMaxStack(4 << 20)
	if len(os.Args) != 1 {
		return
	}
	if unix.Setrlimit(unix.RLIMIT_CORE, &unix.Rlimit{Cur: 0, Max: 0}) != nil {
		return
	}
	if unix.Setrlimit(unix.RLIMIT_CPU, &unix.Rlimit{Cur: 12, Max: 12}) != nil {
		return
	}
	if unix.Setrlimit(unix.RLIMIT_NOFILE, &unix.Rlimit{Cur: 64, Max: 64}) != nil {
		return
	}
	// Go reserves a large address space. Hard address limit complements the
	// parent's resource setup; the Go memory limit is NOT a hard RSS limit.
	if unix.Setrlimit(unix.RLIMIT_AS, &unix.Rlimit{Cur: 2 << 30, Max: 2 << 30}) != nil {
		return
	}
	time.AfterFunc(15*time.Second, func() { os.Exit(70) })
	if c0testnative.Inspect(3, 4) == nil {
		result = success
	}
}
