package main
import "fmt"
func work(seed int32) int32 {
    var a [16]int32
    s := seed
    var i int32 = 0
    for ; i < 16; i++ { a[i] = s + i*7 }
    for i = 0; i < 16; i++ { s += a[i] ^ (a[(i*3)&15] + i) }
    return s
}
func main() {
    var acc int32 = 0
    for i := int32(0); i < 1000000; i++ { acc = (acc + work(i)) & 0xffffff }
    fmt.Println(acc)
}