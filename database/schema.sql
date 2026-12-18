DROP DATABASE IF EXISTS enroute;
CREATE DATABASE enroute;
USE enroute;

CREATE TABLE Customer (
    Cust_ID        INT AUTO_INCREMENT PRIMARY KEY,
    Cust_FName     VARCHAR(20)  NOT NULL,
    Cust_LName     VARCHAR(20)  NOT NULL,
    Cust_Email     VARCHAR(255) NOT NULL UNIQUE,
    Phone_Num      VARCHAR(20)  NOT NULL UNIQUE,
    Password_Hash  VARCHAR(255) NOT NULL
);

CREATE TABLE Employee (
    Emp_ID          INT AUTO_INCREMENT PRIMARY KEY,
    Emp_FName       VARCHAR(20)  NOT NULL,
    Emp_LName       VARCHAR(20)  NOT NULL,
    Emp_Email       VARCHAR(255) NOT NULL UNIQUE,
    Phone_Num       VARCHAR(20)  NOT NULL UNIQUE,
    Password_Hash   VARCHAR(255) NOT NULL,
    License_Number  VARCHAR(255) NOT NULL UNIQUE
);

CREATE TABLE Vehicle (
    Vin_Number     CHAR(17)    PRIMARY KEY,
    Emp_ID         INT         NOT NULL,
    Make           VARCHAR(50) NOT NULL,
    Model          VARCHAR(50) NOT NULL,
    License_Plate  VARCHAR(20) NOT NULL UNIQUE,

    CONSTRAINT fk_vehicle_employee
        FOREIGN KEY (Emp_ID) REFERENCES Employee (Emp_ID),
    CONSTRAINT uq_vehicle_driver UNIQUE (Vin_Number, Emp_ID)
);

CREATE TABLE Ride (
    Ride_ID            INT AUTO_INCREMENT PRIMARY KEY,
    Cust_ID            INT          NOT NULL,
    Emp_ID             INT          NULL,
    Vin_Number         CHAR(17)     NULL,
    Fare               DECIMAL(8,2) NOT NULL,
    Pick_Up_Location   VARCHAR(255) NOT NULL,
    Drop_Off_Location  VARCHAR(255) NOT NULL,
    Ride_Status        ENUM('Requested', 'Accepted', 'In Progress', 'Completed', 'Canceled')
                       NOT NULL DEFAULT 'Requested',
    Requested_At       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    Completed_At       DATETIME     NULL,

    CONSTRAINT fk_ride_customer
        FOREIGN KEY (Cust_ID) REFERENCES Customer (Cust_ID),
    CONSTRAINT fk_ride_vehicle_driver
        FOREIGN KEY (Vin_Number, Emp_ID) REFERENCES Vehicle (Vin_Number, Emp_ID),
    CONSTRAINT chk_ride_driver CHECK (
        (Ride_Status IN ('Requested', 'Canceled')
            AND Emp_ID IS NULL AND Vin_Number IS NULL)
        OR
        (Ride_Status IN ('Accepted', 'In Progress', 'Completed')
            AND Emp_ID IS NOT NULL AND Vin_Number IS NOT NULL)
    ),
    CONSTRAINT chk_ride_completed_at CHECK (
        (Ride_Status = 'Completed' AND Completed_At IS NOT NULL)
        OR
        (Ride_Status <> 'Completed' AND Completed_At IS NULL)
    )
);

CREATE TABLE Rating (
    Rating_ID  INT AUTO_INCREMENT PRIMARY KEY,
    Ride_ID    INT     NOT NULL UNIQUE,
    Score      TINYINT NOT NULL,

    CONSTRAINT fk_rating_ride
        FOREIGN KEY (Ride_ID) REFERENCES Ride (Ride_ID),
    CONSTRAINT chk_rating_score CHECK (Score BETWEEN 1 AND 5)
);

CREATE TABLE Payment_Method (
    Payment_Method_ID  INT AUTO_INCREMENT PRIMARY KEY,
    Cust_ID            INT          NOT NULL,
    Card_Type          VARCHAR(40)  NOT NULL,
    Last_Four_Digits   CHAR(4)      NOT NULL,
    Payment_Token      VARCHAR(255) NOT NULL UNIQUE,

    CONSTRAINT fk_payment_method_customer
        FOREIGN KEY (Cust_ID) REFERENCES Customer (Cust_ID),
    CONSTRAINT chk_last_four_digits CHECK (Last_Four_Digits REGEXP '^[0-9]{4}$')
);

CREATE TABLE Payment (
    Payment_ID         INT AUTO_INCREMENT PRIMARY KEY,
    Payment_Method_ID  INT          NOT NULL,
    Ride_ID            INT          NOT NULL UNIQUE,
    Amount             DECIMAL(8,2) NOT NULL,
    Payment_Status     ENUM('Pending', 'Completed', 'Refunded', 'Failed')
                       NOT NULL DEFAULT 'Pending',
    Tip                DECIMAL(8,2) NULL,
    Paid_At            DATETIME     NOT NULL,

    CONSTRAINT fk_payment_payment_method
        FOREIGN KEY (Payment_Method_ID) REFERENCES Payment_Method (Payment_Method_ID),
    CONSTRAINT fk_payment_ride
        FOREIGN KEY (Ride_ID) REFERENCES Ride (Ride_ID)
);
