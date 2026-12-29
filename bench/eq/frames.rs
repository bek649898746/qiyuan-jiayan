fn work(seed: i32) -> i32 {
    let mut a = [0i32; 16];
    let mut s = seed;
    let mut i = 0i32;
    while i < 16 { a[i as usize] = s + i * 7; i += 1; }
    i = 0;
    while i < 16 { s = s.wrapping_add(a[i as usize] ^ (a[((i * 3) & 15) as usize] + i)); i += 1; }
    s
}
fn main() {
    let mut acc: i32 = 0;
    let mut i = 0i32;
    while i < 1_000_000 { acc = acc.wrapping_add(work(i)) & 0xffffff; i += 1; }
    println!("{}", acc);
}