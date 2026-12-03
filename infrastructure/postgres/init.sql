-- CareFlow PostgreSQL Initialization: Extensions, RLS & Immutability Triggers
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";

-- Helper to apply tenant isolation RLS on any table with organization_id
CREATE OR REPLACE FUNCTION careflow_apply_tenant_rls(target_table regclass) RETURNS void AS $$
BEGIN
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', target_table);
    EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY', target_table);
    EXECUTE format('DROP POLICY IF EXISTS careflow_tenant_isolation ON %s', target_table);
    EXECUTE format(
        'CREATE POLICY careflow_tenant_isolation ON %s USING (organization_id = NULLIF(current_setting(''app.current_organization_id'', true), '''')::uuid)',
        target_table
    );
END;
$$ LANGUAGE plpgsql;

-- Append-only enforcement function for audit_logs, security_events, financial_ledger, inventory_transactions
CREATE OR REPLACE FUNCTION careflow_block_mutation() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Table % is append-only; % operations are prohibited.', TG_TABLE_NAME, TG_OP;
END;
$$ LANGUAGE plpgsql;
