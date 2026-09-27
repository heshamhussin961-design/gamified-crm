// antd 5 + React 19: من غيره Modal.confirm و message بيتنده ومايظهرش حاجة
// (زرار «مسح نهائي» كان بيدوس ومايحصلش أي حاجة).
import '@ant-design/v5-patch-for-react-19';
import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles.css';

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
