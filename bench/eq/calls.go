package main
import "fmt"
type fn func(int32) int32
func op0(x int32) int32 { return x + 3 }
func op1(x int32) int32 { return x*5 + 1 }
func op2(x int32) int32 { return (x ^ 17) - 2 }
func op3(x int32) int32 { return x - 7 }
func direct(x int32) int32 { return (x & 255) + 11 }
var table = [4]fn{op0, op1, op2, op3}
func main() {
    var s int32 = 1
    for i := int32(0); i < 20000000; i++ {
        t := table[i & 3](s)
        s = (t + direct(i)) & 0x7fffffff
        s = (s ^ (s >> 3)) & 0x7fffffff
    }
    fmt.Println(s)
}