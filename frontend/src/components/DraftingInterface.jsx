import React, { useState } from 'react';
import axios from 'axios';

const DraftingInterface = () => {
  const [description, setDescription] = useState('');
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  const handleDraft = async () => {
    if (!description.trim()) {
      alert('Please provide details about the document you need');
      return;
    }

    setLoading(true);
    try {
      const response = await axios.post('http://localhost:8000/draft-document', {
        description: description,
        session_id: 'default'
      });

      setResult(response.data);
    } catch (error) {
      console.error('Error drafting document:', error);
      alert('Error drafting document. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const copyToClipboard = () => {
    navigator.clipboard.writeText(result.document);
    alert('Document copied to clipboard!');
  };

  const downloadDocument = () => {
    const blob = new Blob([result.document], { type: 'text/plain' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${result.document_type}_${Date.now()}.txt`;
    a.click();
  };

  return (
    <div className="drafting-container">
      <h2>📄 Legal Document Drafting</h2>
      
      <div className="input-section">
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Describe the document you need. For example:&#10;&#10;'I need a legal notice for eviction. Tenant: Raj Kumar, 123 Main St, Delhi. Landlord: Amit Sharma. Rent not paid for 6 months since Jan 2025. Monthly rent Rs 20,000. Property at 456 Park Road, Delhi.'"
          rows={10}
          style={{ width: '100%', padding: '10px', marginBottom: '10px' }}
        />
        
        <button 
          onClick={handleDraft}
          disabled={loading}
          style={{ padding: '10px 20px', fontSize: '16px' }}
        >
          {loading ? 'Drafting...' : '📝 Draft Document'}
        </button>
      </div>

      {result && (
        <div className="result-section" style={{ marginTop: '20px' }}>
          {result.success ? (
            <>
              <h3>
                {result.document_type?.replace(/_/g, ' ').toUpperCase()}
                <span style={{ marginLeft: '10px', fontSize: '14px', color: '#666' }}>
                  ({result.category})
                </span>
              </h3>
              
              <div 
                style={{ 
                  whiteSpace: 'pre-wrap', 
                  backgroundColor: '#f5f5f5', 
                  padding: '20px', 
                  borderRadius: '5px',
                  fontFamily: 'monospace',
                  maxHeight: '500px',
                  overflow: 'auto'
                }}
              >
                {result.document}
              </div>

              <div style={{ marginTop: '15px' }}>
                <button onClick={copyToClipboard} style={{ marginRight: '10px' }}>
                  📋 Copy to Clipboard
                </button>
                <button onClick={downloadDocument}>
                  💾 Download
                </button>
              </div>

              <p style={{ color: '#e74c3c', marginTop: '15px', fontSize: '12px' }}>
                ⚠️ {result.disclaimer}
              </p>
            </>
          ) : (
            <div style={{ color: '#e74c3c' }}>
              <p>{result.message}</p>
              {result.needs_more_info && (
                <p style={{ marginTop: '10px', fontSize: '14px' }}>
                  Please provide more details in the description box above.
                </p>
              )}
            </div>
          )}
        </div>
      )}

      <div className="examples" style={{ marginTop: '30px', fontSize: '14px', color: '#666' }}>
        <h4>Example Requests:</h4>
        <ul>
          <li>"Draft FIR for theft of mobile phone on 15th Oct 2025 at Delhi Railway Station"</li>
          <li>"Legal notice for breach of contract. Party A: ABC Ltd, Party B: XYZ Corp. Contract dated 1st Jan 2025 for Rs 5 lakhs"</li>
          <li>"Divorce petition mutual consent for Ram and Sita married on 1st Jan 2020"</li>
        </ul>
      </div>
    </div>
  );
};

export default DraftingInterface;
