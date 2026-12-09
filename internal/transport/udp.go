package transport

import (
	"fmt"
	"io"
	"net"
	"net/netip"
	"time"
)

// UDP is the A00 reference: fixed IPv4 endpoints, unconnected UDP.
type UDP struct {
	conn *net.UDPConn
	peer netip.AddrPort
}

var _ Transport = (*UDP)(nil)

func OpenUDP(bind, peer netip.AddrPort) (*UDP, error) {
	if !bind.Addr().Is4() || !peer.Addr().Is4() || peer.Port() == 0 ||
		bind.Addr().IsUnspecified() || peer.Addr().IsUnspecified() ||
		bind.Addr().IsMulticast() || peer.Addr().IsMulticast() {
		return nil, fmt.Errorf("explicit IPv4 unicast bind and peer required")
	}
	conn, err := net.ListenUDP("udp4", net.UDPAddrFromAddrPort(bind))
	if err != nil {
		return nil, err
	}
	return &UDP{conn: conn, peer: peer}, nil
}

func (u *UDP) LocalAddr() netip.AddrPort {
	return u.conn.LocalAddr().(*net.UDPAddr).AddrPort()
}

func (u *UDP) SetDeadline(t time.Time) error { return u.conn.SetDeadline(t) }

func (u *UDP) Send(frame []byte) error {
	n, err := u.conn.WriteToUDPAddrPort(frame, u.peer)
	if err != nil {
		return err
	}
	if n != len(frame) {
		return io.ErrShortWrite
	}
	return nil
}

func (u *UDP) Receive() ([]byte, error) {
	// Larger than the largest IPv4 UDP payload: never truncate a valid packet
	// to the expected frame size and accidentally accept it.
	buf := make([]byte, 65535)
	n, from, err := u.conn.ReadFromUDPAddrPort(buf)
	if err != nil {
		return nil, err
	}
	if from != u.peer {
		return nil, ErrForeign
	}
	return buf[:n], nil
}

func (u *UDP) Close() error { return u.conn.Close() }
