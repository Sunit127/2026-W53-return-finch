BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS returns (
    id INTEGER PRIMARY KEY,
    item TEXT NOT NULL,
    shop TEXT NOT NULL,
    cents INTEGER NOT NULL CHECK(cents BETWEEN 1 AND 999999999),
    deadline TEXT NOT NULL,
    method TEXT NOT NULL CHECK(method IN ('Store','Mail','Pickup')),
    note TEXT NOT NULL,
    sent TEXT,
    received INTEGER CHECK(received BETWEEN 0 AND cents),
    CHECK(received IS NULL OR sent IS NOT NULL)
);
PRAGMA user_version=1;
COMMIT;
