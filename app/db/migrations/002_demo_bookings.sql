-- Tara Angkor Hotel RAG bot: demo hotel bookings table.

CREATE TABLE IF NOT EXISTS demo_bookings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference_code TEXT NOT NULL UNIQUE,
    telegram_user_id BIGINT NOT NULL,
    telegram_chat_id BIGINT NOT NULL,
    selection_type TEXT NOT NULL CHECK (selection_type IN ('room', 'package')),
    selection_name TEXT NOT NULL,
    price_label TEXT NOT NULL,
    check_in_date DATE NOT NULL,
    check_out_date DATE NOT NULL,
    nights INT NOT NULL CHECK (nights > 0),
    guests_label TEXT NOT NULL,
    guest_name TEXT NOT NULL,
    contact TEXT NOT NULL,
    special_request TEXT NOT NULL DEFAULT 'None',
    status TEXT NOT NULL DEFAULT 'demo_confirmed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_demo_bookings_user_created
    ON demo_bookings (telegram_user_id, created_at DESC);
