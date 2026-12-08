-- Enable pgvector so embedding columns can be added when retrieval lands
-- (KAN-109). Provisioned now (KAN-122) so the extension is ready; the event
-- table itself is created by the application on startup.
CREATE EXTENSION IF NOT EXISTS vector;
