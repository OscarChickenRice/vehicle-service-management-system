-- Add the appointment lifecycle status without changing payment or maintenance data.
-- Safe to rerun: the column is only backfilled when it is first introduced.
USE vehicle_workshop;

SET @appointment_status_missing = (
    SELECT COUNT(*) = 0
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'WORKSHOP_APPOINTMENT'
      AND column_name = 'Appointment_Status'
);

SET @add_appointment_status_sql = IF(
    @appointment_status_missing,
    'ALTER TABLE WORKSHOP_APPOINTMENT ADD COLUMN Appointment_Status VARCHAR(20) NOT NULL DEFAULT ''Pending'' AFTER notes',
    'SELECT 1'
);
PREPARE add_appointment_status FROM @add_appointment_status_sql;
EXECUTE add_appointment_status;
DEALLOCATE PREPARE add_appointment_status;

SET @backfill_appointment_status_sql = IF(
    @appointment_status_missing,
    'UPDATE WORKSHOP_APPOINTMENT SET Appointment_Status = CASE status WHEN ''Scheduled'' THEN ''Pending'' WHEN ''Checked-In'' THEN ''Confirmed'' WHEN ''In Progress'' THEN ''In Progress'' WHEN ''Completed'' THEN ''Completed'' WHEN ''Cancelled'' THEN ''Cancelled'' ELSE ''Pending'' END',
    'SELECT 1'
);
PREPARE backfill_appointment_status FROM @backfill_appointment_status_sql;
EXECUTE backfill_appointment_status;
DEALLOCATE PREPARE backfill_appointment_status;

ALTER TABLE WORKSHOP_APPOINTMENT
    DROP INDEX appointment_slot,
    MODIFY COLUMN Appointment_Status ENUM(
        'Pending', 'Confirmed', 'In Progress', 'Completed', 'Cancelled'
    ) NOT NULL DEFAULT 'Pending',
    MODIFY COLUMN active_slot TINYINT
        GENERATED ALWAYS AS (IF(Appointment_Status = 'Cancelled', NULL, 1)) STORED,
    ADD UNIQUE KEY appointment_slot (date, time_slot, bay, active_slot);
