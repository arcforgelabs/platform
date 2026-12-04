// Raw check enums must not inherit Core's forward-compatible data elision.
package statefile

import (
	"bytes"
	"encoding/json"
)

// These are the COMPLETE serialized enums written by pinned Core 1.13.1's
// encodeCheckableObjectKindV4 and encodeCheckStatusV4, not its lossy defaults.
func c0testRawCheckResults(src json.RawMessage) error {
	if bytes.Equal(bytes.TrimSpace(src), []byte("null")) {
		return nil
	}
	aggregates, e := rawList(src)
	if e != nil || len(aggregates) > 4096 {
		return c0testStateRefused
	}
	objectCount := 0
	for _, blob := range aggregates {
		aggregate, e := rawObject(blob)
		if e != nil {
			return c0testStateRefused
		}
		kind, e := rawString(aggregate["object_kind"])
		if e != nil {
			return c0testStateRefused
		}
		switch kind {
		case "resource", "output", "check", "var":
		default:
			return c0testStateRefused
		}
		status, e := rawString(aggregate["status"])
		if e != nil || !c0testKnownCheckStatus(status) {
			return c0testStateRefused
		}
		objects, ok := aggregate["objects"]
		if !ok {
			return c0testStateRefused
		}
		if bytes.Equal(bytes.TrimSpace(objects), []byte("null")) {
			continue
		}
		list, e := rawList(objects)
		if e != nil {
			return c0testStateRefused
		}
		objectCount += len(list)
		if objectCount > 4096 {
			return c0testStateRefused
		}
		for _, object := range list {
			raw, e := rawObject(object)
			if e != nil {
				return c0testStateRefused
			}
			status, e := rawString(raw["status"])
			if e != nil || !c0testKnownCheckStatus(status) {
				return c0testStateRefused
			}
		}
	}
	return nil
}
func c0testKnownCheckStatus(status string) bool {
	switch status {
	case "pass", "fail", "error", "unknown":
		return true
	default:
		return false
	}
}
