package main
import ("fmt"; "os")
func main() {
    var s int64 = 0
    for i := int64(0); i < 200000000; i++ { s += (i & 7) }
    fmt.Printf("LOOPSUM %d\n", s)
    os.Exit(int(s & 255))
}