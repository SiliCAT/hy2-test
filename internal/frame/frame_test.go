package frame

import (
	"bytes"
	"testing"
)

func TestPatterns(t *testing.T) {
	for _, s := range []Spec{{"random",64,1},{"zero",512,1},{"fixed",512,1},{"frame",1514,1},{"vlan",1518,1}} {
		if err := s.Validate(); err != nil { t.Fatal(err) }
		a, b := s.Bytes(0), s.Bytes(1)
		if len(a) != s.Size || !bytes.Equal(a, s.Bytes(0)) { t.Fatal(s) }
		if bytes.Equal(a,b) == s.Distinct() { t.Fatal("sequence semantics", s) }
		switch s.Pattern {
		case "zero": if !bytes.Equal(a,make([]byte,s.Size)) { t.Fatal("not all zero") }
		case "fixed": if !bytes.Equal(a,bytes.Repeat([]byte{0xa5},s.Size)) { t.Fatal("not fixed") }
		case "frame": if !bytes.Equal(a[12:14],[]byte{0x88,0xb5}) { t.Fatal("EtherType") }
		case "vlan": if !bytes.Equal(a[12:18],[]byte{0x81,0,0,1,0x88,0xb5}) { t.Fatal("VLAN") }
		}
	}
	if (Spec{"frame",1518,1}).Validate() == nil { t.Fatal("invalid size accepted") }
}
