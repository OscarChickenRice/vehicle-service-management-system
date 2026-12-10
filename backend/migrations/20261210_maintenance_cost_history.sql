-- Add a staff-configurable service charge while preserving existing maintenance data.
-- Existing rows receive 0.00; no service price is invented or applied retroactively.
SET @service_charge_exists = (
    SELECT COUNT(*) FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'MAINTENANCE_RECORD'
      AND column_name = 'Service_Charge'
);
SET @add_service_charge_sql = IF(
    @service_charge_exists = 0,
    'ALTER TABLE MAINTENANCE_RECORD ADD COLUMN Service_Charge DECIMAL(10,2) NOT NULL DEFAULT 0.00 AFTER Labor_Cost',
    'SELECT 1'
);
PREPARE add_service_charge FROM @add_service_charge_sql;
EXECUTE add_service_charge;
DEALLOCATE PREPARE add_service_charge;
