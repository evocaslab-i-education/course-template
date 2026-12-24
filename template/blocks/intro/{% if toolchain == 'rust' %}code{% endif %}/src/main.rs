//! Say hello: the first program of the course.

/// Return the greeting for `name`.
fn greeting(name: &str) -> String {
    format!("Hello, {name}!")
}

fn main() {
    println!("{}", greeting("world"));
}

#[cfg(test)]
mod tests {
    use super::greeting;

    #[test]
    fn names_the_person() {
        assert_eq!(greeting("Ada"), "Hello, Ada!");
    }
}
