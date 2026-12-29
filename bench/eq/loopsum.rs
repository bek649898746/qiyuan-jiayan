fn main() {
    let mut s: i64 = 0;
    let mut i: i64 = 0;
    while i < 200_000_000 {
        s = s.wrapping_add(i & 7);
        i += 1;
    }
    println!("LOOPSUM {}", s);
    std::process::exit((s & 255) as i32);
}