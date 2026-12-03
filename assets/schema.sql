-- Portfolio Price History Database

CREATE TABLE IF NOT EXISTS stocks (
  id INT PRIMARY KEY AUTO_INCREMENT,
  symbol VARCHAR(20) UNIQUE NOT NULL,
  name VARCHAR(255) NOT NULL,
  yahoo_ticker VARCHAR(50) NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS price_history (
  id INT PRIMARY KEY AUTO_INCREMENT,
  stock_id INT NOT NULL,
  date DATE NOT NULL,
  open DECIMAL(10, 2),
  high DECIMAL(10, 2),
  low DECIMAL(10, 2),
  close DECIMAL(10, 2),
  volume BIGINT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (stock_id) REFERENCES stocks(id),
  UNIQUE KEY unique_stock_date (stock_id, date),
  INDEX idx_stock_date (stock_id, date)
);

CREATE TABLE IF NOT EXISTS indicators (
  id INT PRIMARY KEY AUTO_INCREMENT,
  stock_id INT NOT NULL,
  date DATE NOT NULL,
  rsi DECIMAL(5, 2),
  macd_line DECIMAL(10, 4),
  macd_signal DECIMAL(10, 4),
  bb_upper DECIMAL(10, 2),
  bb_middle DECIMAL(10, 2),
  bb_lower DECIMAL(10, 2),
  sma20 DECIMAL(10, 2),
  sma50 DECIMAL(10, 2),
  ema12 DECIMAL(10, 2),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (stock_id) REFERENCES stocks(id),
  UNIQUE KEY unique_stock_date (stock_id, date),
  INDEX idx_stock_date (stock_id, date)
);

CREATE TABLE IF NOT EXISTS portfolio_meta (
  id INT PRIMARY KEY AUTO_INCREMENT,
  symbol VARCHAR(20) UNIQUE NOT NULL,
  qty INT DEFAULT 0,
  avg_cost DECIMAL(10, 2),
  stop_loss DECIMAL(10, 2),
  slot INT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Insert portfolio stocks
INSERT IGNORE INTO stocks (symbol, name, yahoo_ticker) VALUES
('NAUKRI', 'Info Edge India', 'NAUKRI.NS'),
('BAJFINANCE', 'Bajaj Finance', 'BAJFINANCE.NS'),
('ICICIBANK', 'ICICI Bank', 'ICICIBANK.NS'),
('HAL', 'Hindustan Aeronautics', 'HAL.NS'),
('BEL', 'Bharat Electronics', 'BEL.NS'),
('CHOLAFIN', 'Cholamandalam Investment', 'CHOLAFIN.NS'),
('WAAREEENER', 'Waaree Energies', 'WAAREEENER.NS'),
('IEX', 'Indian Energy Exchange', 'IEX.NS'),
('POLICYBZR', 'PB Fintech', 'POLICYBZR.NS'),
('IONEXCHANG', 'Ion Exchange India', 'IONEXCHANG.NS'),
('LT', 'Larsen & Toubro', 'LT.NS'),
('LALPATHLAB', 'Dr Lal PathLabs', 'LALPATHLAB.NS'),
('DATAPATTNS', 'Data Patterns India', 'DATAPATTNS.NS'),
('NETWEB', 'Netweb Technologies', 'NETWEB.NS'),
('MCX', 'Multi Commodity Exchange', 'MCX.NS'),
('BSE', 'BSE Limited', 'BSE.NS'),
('EICHERMOT', 'Eicher Motors', 'EICHERMOT.NS'),
('SBIN', 'State Bank of India', 'SBIN.NS'),
('KEI', 'KEI Industries', 'KEI.NS'),
('MAZDOCK', 'Mazagon Dock Shipbuilders', 'MAZDOCK.NS'),
('TITAN', 'Titan Company', 'TITAN.NS'),
('M&M', 'Mahindra & Mahindra', 'M&M.NS'),
('PERSISTENT', 'Persistent Systems', 'PERSISTENT.NS'),
('RELIANCE', 'Reliance Industries', 'RELIANCE.NS'),
('CDSL', 'Central Depository Services', 'CDSL.NS'),
('ABB', 'ABB India', 'ABB.NS'),
('CUMMINSIND', 'Cummins India', 'CUMMINSIND.NS'),
('APOLLOHOSP', 'Apollo Hospitals', 'APOLLOHOSP.NS'),
('HCLTECH', 'HCL Technologies', 'HCLTECH.NS'),
('HDFCAMC', 'HDFC Asset Management', 'HDFCAMC.NS'),
('BRITANNIA', 'Britannia Industries', 'BRITANNIA.NS'),
('BAJAJ-AUTO', 'Bajaj Auto', 'BAJAJ-AUTO.NS'),
('GRSE', 'Garden Reach Shipbuilders', 'GRSE.NS'),
('BHARTIARTL', 'Bharti Airtel', 'BHARTIARTL.NS'),
('EMMVEE', 'Emmvee Photovoltaics', 'EMMVEE.NS');
