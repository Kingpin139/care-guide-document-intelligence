# Database Schema

## documents

| Column        | Type    | Notes                                      |
|---------------|---------|--------------------------------------------|
| id            | INTEGER | PK                                         |
| filename      | TEXT    | Original name                              |
| stored_path   | TEXT    | Absolute path on disk                      |
| file_type     | TEXT    | Extension                                  |
| sha256        | TEXT    | Content hash                               |
| size_bytes    | INTEGER |                                            |
| status        | TEXT    | uploaded / processing / completed / needs_review / failed |
| page_count    | INTEGER |                                            |
| error_message | TEXT    |                                            |
| result        | TEXT    | JSON: {data, confidence, uncertain_fields, ingest_method} |
| issues        | TEXT    | JSON array of {code, message}              |
| audit         | TEXT    | JSON array of corrections                  |
| created_at    | DATETIME|                                            |
| updated_at    | DATETIME|                                            |
