CREATE DATABASE IF NOT EXISTS vehicle_workshop CHARACTER SET utf8mb4;
USE vehicle_workshop;

CREATE TABLE IF NOT EXISTS CUSTOMER (
    Customer_ID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    Cus_Name VARCHAR(100) NOT NULL,
    Phone VARCHAR(15) NOT NULL,
    Email VARCHAR(100) UNIQUE,
    Street_Address VARCHAR(255) NOT NULL,
    Zip_Code VARCHAR(10) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS VEHICLE (
    Vehicle_ID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    License_Plate VARCHAR(15) NOT NULL UNIQUE,
    VIN VARCHAR(17) UNIQUE,
    Make VARCHAR(50) NOT NULL,
    Model VARCHAR(50) NOT NULL,
    `Year` SMALLINT UNSIGNED NOT NULL,
    Color VARCHAR(30),
    Customer_ID INT UNSIGNED NOT NULL,
    CONSTRAINT vehicle_owner FOREIGN KEY (Customer_ID)
        REFERENCES CUSTOMER (Customer_ID) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS WORKSHOP_ACCOUNT (
    Account_ID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    Username VARCHAR(50) NOT NULL UNIQUE,
    Password_Hash VARCHAR(255) NOT NULL,
    Role ENUM('admin', 'customer', 'superadmin') NOT NULL,
    Customer_ID INT UNSIGNED UNIQUE,
    Active BOOLEAN NOT NULL DEFAULT TRUE,
    FOREIGN KEY (Customer_ID) REFERENCES CUSTOMER (Customer_ID) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS WORKSHOP_SESSION (
    Token_Hash CHAR(64) PRIMARY KEY,
    Account_ID INT UNSIGNED NOT NULL,
    Expires_At DATETIME NOT NULL,
    INDEX (Expires_At),
    FOREIGN KEY (Account_ID) REFERENCES WORKSHOP_ACCOUNT (Account_ID) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Upgrade existing installations as well as fresh databases.
ALTER TABLE WORKSHOP_ACCOUNT MODIFY Role ENUM('admin', 'customer', 'superadmin') NOT NULL;


CREATE TABLE IF NOT EXISTS WORKSHOP_APPOINTMENT (
    appointment_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    customer_id INT UNSIGNED,
    customer_name VARCHAR(100) NOT NULL,
    phone VARCHAR(40) NOT NULL,
    plate VARCHAR(20) NOT NULL,
    vehicle_model VARCHAR(105) NOT NULL,
    service_type VARCHAR(40) NOT NULL,
    date DATE NOT NULL,
    time_slot VARCHAR(20) NOT NULL,
    bay VARCHAR(20) NOT NULL,
    notes VARCHAR(1000) NOT NULL DEFAULT '',
    Appointment_Status ENUM('Pending', 'Confirmed', 'In Progress', 'Completed', 'Cancelled') NOT NULL DEFAULT 'Pending',
    active_slot TINYINT GENERATED ALWAYS AS (IF(Appointment_Status = 'Cancelled', NULL, 1)) STORED,
    UNIQUE KEY appointment_slot (date, time_slot, bay, active_slot),
    INDEX (customer_id),
    FOREIGN KEY (customer_id) REFERENCES CUSTOMER (Customer_ID) ON DELETE RESTRICT
) ENGINE=InnoDB;

-- Add the composite key on existing installations too. The payment foreign key
-- uses it to ensure an appointment belongs to the same customer as the payment.
SET @appointment_customer_key_exists = (
    SELECT COUNT(*) FROM information_schema.statistics
    WHERE table_schema = DATABASE()
      AND table_name = 'WORKSHOP_APPOINTMENT'
      AND index_name = 'appointment_customer'
);
SET @appointment_customer_key_sql = IF(
    @appointment_customer_key_exists = 0,
    'ALTER TABLE WORKSHOP_APPOINTMENT ADD UNIQUE KEY appointment_customer (appointment_id, customer_id)',
    'SELECT 1'
);
PREPARE add_appointment_customer_key FROM @appointment_customer_key_sql;
EXECUTE add_appointment_customer_key;
DEALLOCATE PREPARE add_appointment_customer_key;

-- Payments can only reference an appointment owned by the selected customer.
CREATE TABLE IF NOT EXISTS PAYMENT (
    Payment_ID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    Customer_ID INT UNSIGNED NOT NULL,
    Appointment_ID INT UNSIGNED NOT NULL,
    Amount DECIMAL(10,2) NOT NULL,
    Payment_Method ENUM('Cash', 'Card', 'Online Banking') NOT NULL,
    Payment_Status ENUM('Pending', 'Paid', 'Refunded') NOT NULL DEFAULT 'Pending',
    Payment_Date DATE NOT NULL,
    INDEX idx_payment_customer (Customer_ID),
    INDEX idx_payment_appointment_customer (Appointment_ID, Customer_ID),
    INDEX idx_payment_date_status (Payment_Date, Payment_Status),
    CONSTRAINT payment_customer FOREIGN KEY (Customer_ID)
        REFERENCES CUSTOMER (Customer_ID) ON DELETE RESTRICT,
    CONSTRAINT payment_appointment_customer FOREIGN KEY (Appointment_ID, Customer_ID)
        REFERENCES WORKSHOP_APPOINTMENT (appointment_id, customer_id) ON DELETE RESTRICT
) ENGINE=InnoDB;


-- Spare parts inventory (Member C)
CREATE TABLE IF NOT EXISTS spare_parts (
    part_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    part_name VARCHAR(100) NOT NULL UNIQUE,
    quantity INT UNSIGNED NOT NULL DEFAULT 0,
    minimum_stock INT UNSIGNED NOT NULL DEFAULT 0,
    unit_price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    INDEX idx_spare_parts_stock (quantity, minimum_stock)
) ENGINE=InnoDB;

-- Maintenance records and parts consumed per job
CREATE TABLE IF NOT EXISTS MAINTENANCE_RECORD (
    Maintenance_ID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    Appointment_ID INT UNSIGNED UNIQUE,
    Vehicle_ID INT UNSIGNED NOT NULL,
    Mechanic_Name VARCHAR(100) NOT NULL,
    Mileage INT UNSIGNED NOT NULL DEFAULT 0,
    Service_Details VARCHAR(1000) NOT NULL,
    Labor_Cost DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    Service_Charge DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    Parts_Cost DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    Total_Cost DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    Status ENUM('Pending', 'In Progress', 'Completed') NOT NULL DEFAULT 'Pending',
    Service_Date DATE NOT NULL,
    Next_Service_Date DATE NULL,
    INDEX idx_maintenance_vehicle (Vehicle_ID),
    INDEX idx_maintenance_vehicle_date (Vehicle_ID, Service_Date),
    INDEX idx_maintenance_date_status (Service_Date, Status),
    CONSTRAINT maintenance_appointment FOREIGN KEY (Appointment_ID)
        REFERENCES WORKSHOP_APPOINTMENT (appointment_id) ON DELETE RESTRICT,
    CONSTRAINT maintenance_vehicle FOREIGN KEY (Vehicle_ID)
        REFERENCES VEHICLE (Vehicle_ID) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS MAINTENANCE_PART (
    Maintenance_Part_ID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    Maintenance_ID INT UNSIGNED NOT NULL,
    Part_ID INT UNSIGNED NOT NULL,
    Quantity_Used INT UNSIGNED NOT NULL,
    Unit_Price DECIMAL(10,2) NOT NULL,
    UNIQUE KEY maintenance_part_unique (Maintenance_ID, Part_ID),
    CONSTRAINT maintenance_part_record FOREIGN KEY (Maintenance_ID)
        REFERENCES MAINTENANCE_RECORD (Maintenance_ID) ON DELETE CASCADE,
    CONSTRAINT maintenance_part_item FOREIGN KEY (Part_ID)
        REFERENCES spare_parts (part_id) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ACCOUNT_EMAIL (
    Account_ID INT UNSIGNED PRIMARY KEY,
    Verified_Address VARCHAR(254),
    Pending_Address VARCHAR(254),
    Code_Hash VARCHAR(255),
    Code_Expires DATETIME,
    Attempts INT NOT NULL DEFAULT 0,
    Requested_At DATETIME,
    FOREIGN KEY (Account_ID) REFERENCES WORKSHOP_ACCOUNT(Account_ID) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS WORKSHOP_EMAIL_QUEUE (
    ID BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    Event_Key VARCHAR(100) NOT NULL UNIQUE,
    Recipient VARCHAR(254) NOT NULL,
    Subject VARCHAR(255) NOT NULL,
    Body TEXT NOT NULL,
    Document_JSON TEXT,
    Attempts INT NOT NULL DEFAULT 0,
    Next_Attempt DATETIME NOT NULL,
    Sent_At DATETIME,
    INDEX pending_mail (Sent_At, Next_Attempt, ID)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS SIGNUP_EMAIL_CODE (
    Address VARBINARY(100) PRIMARY KEY,
    Code_Hash VARCHAR(255),
    Requested_At DATETIME,
    Attempts INT NOT NULL DEFAULT 0,
    INDEX (Requested_At)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ACCOUNT_RECOVERY (
    Account_ID INT UNSIGNED PRIMARY KEY,
    Code_Hash VARCHAR(255) NOT NULL,
    Email_Address VARCHAR(254) NOT NULL,
    Password_State CHAR(64) NOT NULL,
    Requested_At DATETIME NOT NULL,
    Attempts INT NOT NULL DEFAULT 0,
    FOREIGN KEY (Account_ID) REFERENCES WORKSHOP_ACCOUNT(Account_ID) ON DELETE CASCADE
) ENGINE=InnoDB;
