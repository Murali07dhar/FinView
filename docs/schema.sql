-- Generated from the migrated database. Source of truth: backend/app/models.py and backend/alembic.

CREATE TABLE analysis_snapshots (
	company_id INTEGER NOT NULL, 
	basis VARCHAR(12) NOT NULL, 
	created_at DATETIME NOT NULL, 
	created_by VARCHAR(254) NOT NULL, 
	"trigger" VARCHAR(300) NOT NULL, 
	engine_version VARCHAR(20) NOT NULL, 
	input_versions JSON NOT NULL, 
	outputs JSON NOT NULL, 
	output_changes JSON NOT NULL, 
	input_changes JSON NOT NULL, 
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);

CREATE TABLE audit_log (
	at DATETIME NOT NULL, 
	user_email VARCHAR(254) NOT NULL, 
	action VARCHAR(40) NOT NULL, 
	company_id INTEGER, 
	company_name VARCHAR(200) NOT NULL, 
	detail VARCHAR(500) NOT NULL, 
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT
);

CREATE TABLE companies (
	name VARCHAR(200) NOT NULL, 
	industry VARCHAR(120) NOT NULL, 
	sector VARCHAR(120) NOT NULL, 
	industry_class VARCHAR(20) NOT NULL, 
	country VARCHAR(80) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	fye_month INTEGER NOT NULL, 
	fye_day INTEGER NOT NULL, 
	ticker VARCHAR(30) NOT NULL, 
	description TEXT NOT NULL, 
	reporting_basis VARCHAR(12) NOT NULL, 
	eps_basis VARCHAR(8) NOT NULL, 
	ni_ocf_years INTEGER NOT NULL, 
	operating_margin_threshold_pp VARCHAR(20), 
	is_sample BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	statements_updated_at DATETIME, 
	last_analysed_at DATETIME, 
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	UNIQUE (name)
);

CREATE TABLE dataset_versions (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	period_id INTEGER NOT NULL, 
	version_no INTEGER NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	unit VARCHAR(12) NOT NULL, 
	share_unit VARCHAR(12) NOT NULL, 
	period_end DATE NOT NULL, 
	data_nature VARCHAR(10) NOT NULL, 
	source_ref VARCHAR(500) NOT NULL, 
	filing_date DATE, 
	filing_vintage INTEGER, 
	change_note TEXT NOT NULL, 
	declarations JSON NOT NULL, 
	entry_method VARCHAR(10) NOT NULL, 
	entered_by VARCHAR(254) NOT NULL, 
	created_at DATETIME NOT NULL, 
	FOREIGN KEY(period_id) REFERENCES financial_periods (id) ON DELETE CASCADE, 
	CONSTRAINT uq_version UNIQUE (period_id, version_no)
);

CREATE TABLE financial_periods (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	company_id INTEGER NOT NULL, 
	fiscal_year INTEGER NOT NULL, 
	basis VARCHAR(12) NOT NULL, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
	CONSTRAINT uq_period UNIQUE (company_id, fiscal_year, basis)
);

CREATE TABLE import_batches (
	company_id INTEGER NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	headers JSON NOT NULL, 
	rows JSON NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	created_by VARCHAR(254) NOT NULL, 
	created_at DATETIME NOT NULL, 
	committed_at DATETIME, 
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);

CREATE TABLE line_values (
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	version_id INTEGER NOT NULL, 
	field_key VARCHAR(60) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	amount VARCHAR(40), 
	note VARCHAR(500) NOT NULL, 
	FOREIGN KEY(version_id) REFERENCES dataset_versions (id) ON DELETE CASCADE, 
	CONSTRAINT uq_line UNIQUE (version_id, field_key)
);

CREATE TABLE market_data (
	company_id INTEGER NOT NULL, 
	as_of DATE NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	share_price VARCHAR(40), 
	market_cap VARCHAR(40), 
	market_cap_unit VARCHAR(12) NOT NULL, 
	expected_eps VARCHAR(40), 
	expected_eps_label VARCHAR(120) NOT NULL, 
	source VARCHAR(500) NOT NULL, 
	entered_by VARCHAR(254) NOT NULL, 
	created_at DATETIME NOT NULL, 
	deleted_at DATETIME, 
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE
);

CREATE TABLE sessions (
	token_hash VARCHAR(64) NOT NULL, 
	user_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	expires_at DATETIME NOT NULL, 
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	UNIQUE (token_hash)
);

CREATE TABLE sqlite_sequence(name,seq);

CREATE TABLE users (
	email VARCHAR(254) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(10) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at DATETIME NOT NULL, 
	id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, 
	UNIQUE (email)
);

CREATE INDEX ix_analysis_snapshots_company_id ON analysis_snapshots (company_id);

CREATE INDEX ix_audit_log_at ON audit_log (at);

CREATE INDEX ix_dataset_versions_period_id ON dataset_versions (period_id);

CREATE INDEX ix_financial_periods_company_id ON financial_periods (company_id);

CREATE INDEX ix_import_batches_company_id ON import_batches (company_id);

CREATE INDEX ix_line_values_version_id ON line_values (version_id);

CREATE INDEX ix_market_data_company_id ON market_data (company_id);

CREATE INDEX ix_sessions_user_id ON sessions (user_id);

