-- Allow vehicles to be registered without a VIN while keeping non-null VINs unique.
USE vehicle_workshop;

ALTER TABLE VEHICLE
    MODIFY COLUMN VIN VARCHAR(17) NULL;
