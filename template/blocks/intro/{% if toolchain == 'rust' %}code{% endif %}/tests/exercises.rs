use intro::goodbye;

// Ignored until the exercise is written; `course.py check` runs it all the same.
#[test]
#[ignore = "exercise"]
fn exercise_1_says_goodbye() {
    assert_eq!(goodbye(), "Goodbye!");
}
