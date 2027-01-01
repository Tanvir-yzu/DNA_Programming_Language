pub async fn report<T: Into<i64>>(total: T) -> serde_json::Value {
    serde_json::json!({"total": total.into()})
}
pub async fn wait() -> i64 {
    std::future::pending().await
}
pub fn fail() -> i64 {
    panic!("adapter test")
}
pub enum Sign {
    Positive,
    Other,
}
pub struct Score {
    pub hits: i64,
}
impl Score {
    pub fn sign(&self) -> Sign {
        if self.hits > 0 {
            Sign::Positive
        } else {
            Sign::Other
        }
    }
}
pub fn positive(sign: &Sign) -> Result<Option<bool>, String> {
    Ok(Some(matches!(sign, Sign::Positive)))
}

pub fn metrics(positives: i64, accuracy: f64) -> serde_json::Value {
    serde_json::json!({"accuracy":accuracy,"positives":positives})
}
