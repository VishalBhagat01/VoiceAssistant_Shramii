CREATE TABLE IF NOT EXISTS customers (
 id integer PRIMARY KEY, name text NOT NULL, address text NOT NULL, opted_out boolean DEFAULT false
);
CREATE TABLE IF NOT EXISTS technicians(id integer PRIMARY KEY, name text NOT NULL);
CREATE TABLE IF NOT EXISTS slots (
 id serial PRIMARY KEY, day date NOT NULL, period text NOT NULL,
 technician_id integer NOT NULL REFERENCES technicians, UNIQUE(day, period, technician_id)
);
CREATE TABLE IF NOT EXISTS visits (
 id serial PRIMARY KEY, customer_id integer REFERENCES customers NOT NULL,
 day date NOT NULL, appliance text NOT NULL, problem text NOT NULL,
 landmark text, slot_id integer UNIQUE REFERENCES slots,
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','confirmed','waiting','cancelled')),
 UNIQUE(customer_id, day),
 CHECK ((status IN ('waiting','cancelled')) = (slot_id IS NULL))
);
CREATE TABLE IF NOT EXISTS waitlist (
 ticket bigserial PRIMARY KEY, visit_id integer UNIQUE NOT NULL REFERENCES visits,
 period text, joined_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS call_responses (
 id bigserial PRIMARY KEY, visit_id integer REFERENCES visits, conversation_id uuid,
 trace_id uuid UNIQUE, response text NOT NULL, decision text NOT NULL,
 reason text NOT NULL, created_at timestamptz DEFAULT now()
);
