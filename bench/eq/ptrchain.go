package main
import "fmt"
func walk(pool *[64]int32, i int) int32 {
    if i >= 64 { return 0 }
    return pool[i] + walk(pool, i+1)
}
func rec(n int32) int32 { if n < 2 { return n }; return rec(n-1) + rec(n-2) }
func main() {
    var pool [64]int32
    for i := 0; i < 64; i++ { pool[i] = int32(i)*3 + 1 }
    var s int32 = 0
    for k := 0; k < 6000; k++ { s = (s + walk(&pool, 0) + rec(18)) & 0xffffff }
    fmt.Println(s)
}