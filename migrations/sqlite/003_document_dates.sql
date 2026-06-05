ALTER TABLE document_classifications ADD COLUMN document_date TEXT;
ALTER TABLE document_classifications ADD COLUMN document_date_precision TEXT NOT NULL DEFAULT 'unknown';
