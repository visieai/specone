// Command greeter prints a greeting.
package main

import (
	"fmt"

	"example.com/greeter/greet"
)

func main() { fmt.Println(greet.Hello("world")) }
