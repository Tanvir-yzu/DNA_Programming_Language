pub fn sum(values: Vec<i64>) -> Option<i64> {
    values.into_iter().try_fold(0i64, i64::checked_add)
}

pub enum Direction {
    Forward,
    Backward,
}

impl Direction {
    pub fn sign(&self) -> i64 {
        match self {
            Direction::Forward => 1,
            Direction::Backward => -1,
        }
    }
}

pub struct Offset {
    pub delta: i64,
}

impl Offset {
    pub fn apply(&self, n: i64) -> Option<i64> {
        n.checked_add(self.delta)
    }
}
