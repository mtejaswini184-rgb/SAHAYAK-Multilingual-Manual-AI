-- SAHAYAK / Multilingual Manual AI Assistant
-- Microsoft SQL Server setup. Run this in SSMS.

IF DB_ID('MultilingualManualAI') IS NULL
    CREATE DATABASE MultilingualManualAI;
GO

USE MultilingualManualAI;
GO

IF OBJECT_ID('dbo.Users','U') IS NULL
CREATE TABLE dbo.Users(
    id INT IDENTITY(1,1) PRIMARY KEY,
    email NVARCHAR(255) NOT NULL UNIQUE,
    password_hash NVARCHAR(500) NOT NULL,
    display_name NVARCHAR(150) NULL,
    role NVARCHAR(80) NOT NULL DEFAULT 'Operator',
    created_at DATETIME2 DEFAULT SYSUTCDATETIME()
);
GO

IF OBJECT_ID('dbo.Manuals','U') IS NULL
CREATE TABLE dbo.Manuals(
    id INT IDENTITY(1,1) PRIMARY KEY,
    title NVARCHAR(255) NOT NULL,
    filename NVARCHAR(255) NOT NULL,
    path NVARCHAR(1000) NOT NULL,
    user_id INT NULL,
    uploaded_at DATETIME2 DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_Manuals_Users FOREIGN KEY(user_id) REFERENCES dbo.Users(id)
);
GO

IF OBJECT_ID('dbo.Conversations','U') IS NULL
CREATE TABLE dbo.Conversations(
    id INT IDENTITY(1,1) PRIMARY KEY,
    manual_id INT NOT NULL,
    user_id INT NULL,
    language NVARCHAR(50) NOT NULL,
    question NVARCHAR(MAX) NOT NULL,
    answer NVARCHAR(MAX) NOT NULL,
    source_page INT NULL,
    created_at DATETIME2 DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_Conversations_Manuals FOREIGN KEY(manual_id) REFERENCES dbo.Manuals(id),
    CONSTRAINT FK_Conversations_Users FOREIGN KEY(user_id) REFERENCES dbo.Users(id)
);
GO

-- Migration for an older SAHAYAK database.
IF COL_LENGTH('dbo.Manuals','user_id') IS NULL
    ALTER TABLE dbo.Manuals ADD user_id INT NULL;
GO

IF COL_LENGTH('dbo.Conversations','user_id') IS NULL
    ALTER TABLE dbo.Conversations ADD user_id INT NULL;
GO

IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name='FK_Manuals_Users')
    ALTER TABLE dbo.Manuals ADD CONSTRAINT FK_Manuals_Users FOREIGN KEY(user_id) REFERENCES dbo.Users(id);
GO

IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name='FK_Conversations_Users')
    ALTER TABLE dbo.Conversations ADD CONSTRAINT FK_Conversations_Users FOREIGN KEY(user_id) REFERENCES dbo.Users(id);
GO
