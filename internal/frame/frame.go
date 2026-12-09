// Package frame generates exact-size reproducible test data.
// The sequence and seed influence bytes within the payload; no wire wrapper.
package frame

import (
	"crypto/sha256"
	"encoding/binary"
	"fmt"
)

type Spec struct {
	Pattern string
	Size int
	Seed uint64
}

func (s Spec) Validate() error {
	if s.Size < 1 || s.Size > 4096 {
		return fmt.Errorf("size must be 1..4096")
	}
	switch s.Pattern {
	case "zero", "fixed":
	case "random":
		if s.Size < 16 {
			return fmt.Errorf("random requires at least 16 bytes")
		}
	case "frame":
		if s.Size < 64 || s.Size > 1514 {
			return fmt.Errorf("frame size must be 64..1514 (no FCS)")
		}
	case "vlan":
		if s.Size < 64 || s.Size > 1518 {
			return fmt.Errorf("vlan size must be 64..1518 (no FCS)")
		}
	default:
		return fmt.Errorf("unknown pattern %q", s.Pattern)
	}
	return nil
}

func (s Spec) Distinct() bool {
	return s.Pattern != "zero" && s.Pattern != "fixed"
}

// Bytes requires a validated Spec. seq starts at zero.
func (s Spec) Bytes(seq uint64) []byte {
	b := make([]byte, s.Size)
	switch s.Pattern {
	case "zero":
		return b
	case "fixed":
		for i := range b {
			b[i] = 0xa5
		}
		return b
	}
	var input [24]byte
	binary.BigEndian.PutUint64(input[:8], s.Seed)
	binary.BigEndian.PutUint64(input[8:16], seq)
	for offset := 0; offset < len(b); offset += sha256.Size {
		binary.BigEndian.PutUint64(input[16:], uint64(offset/sha256.Size))
		h := sha256.Sum256(input[:])
		copy(b[offset:], h[:])
	}
	if s.Pattern == "frame" || s.Pattern == "vlan" {
		// Locally administered unicast addresses and experimental EtherType.
		copy(b[:12], []byte{2,0,0,0,0,2,2,0,0,0,0,1})
		if s.Pattern == "vlan" {
			copy(b[12:18], []byte{0x81,0x00,0x00,0x01,0x88,0xb5})
		} else {
			copy(b[12:14], []byte{0x88,0xb5})
		}
	}
	return b
}
