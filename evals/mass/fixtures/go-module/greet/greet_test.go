package greet

import "testing"

func TestGREET_AC01_says_hello(t *testing.T) {
	if got := Hello("ana"); got != "Hello, ana!" {
		t.Fatalf("Hello(ana) = %q", got)
	}
}
