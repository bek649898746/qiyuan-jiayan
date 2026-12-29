type Fn = fn(i32) -> i32;
fn op0(x: i32) -> i32 { x.wrapping_add(3) }
fn op1(x: i32) -> i32 { x.wrapping_mul(5).wrapping_add(1) }
fn op2(x: i32) -> i32 { (x ^ 17).wrapping_sub(2) }
fn op3(x: i32) -> i32 { x.wrapping_sub(7) }
fn direct(x: i32) -> i32 { (x & 255).wrapping_add(11) }
fn main() {
    let table: [Fn; 4] = [op0, op1, op2, op3];
    let mut s: i32 = 1;
    let mut i = 0i32;
    while i < 20_000_000 {
        let t = table[(i & 3) as usize](s);
        s = t.wrapping_add(direct(i)) & 0x7fffffff;
        s = (s ^ (s >> 3)) & 0x7fffffff;
        i += 1;
    }
    println!("{}", s);
}