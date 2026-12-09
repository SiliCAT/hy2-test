// Package transport defines a datagram boundary, not a byte stream.
package transport

import "errors"

var ErrForeign = errors.New("datagram from unexpected peer")

// Transport preserves one Send call as one datagram; it does not promise
// delivery, ordering or retransmission. Send consumes frame before returning.
// Receive returns caller-owned bytes. One sender and one receiver may run
// concurrently. Close must unblock a pending Receive; callers close once.
type Transport interface {
	Send(frame []byte) error
	Receive() ([]byte, error)
	Close() error
}
