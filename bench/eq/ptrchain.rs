fn walk(pool: &[i32; 64], i: usize) -> i32 {
    if i >= 64 { 0 } else { pool[i] + walk(pool, i + 1) }
}
fn rec(n: i32) -> i32 { if n < 2 { n } else { rec(n - 1) + rec(n - 2) } }
fn main() {
    let mut pool = [0i32; 64];
    for i in 0..64 { pool[i] = i as i32 * 3 + 1; }
    let mut s: i32 = 0;
    for _ in 0..6000 { s = (s.wrapping_add(walk(&pool, 0)).wrapping_add(rec(18))) & 0xffffff; }
    println!("{}", s);
}