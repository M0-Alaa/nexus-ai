import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
  AlertCircle, ArrowUpRight, BookOpenCheck, Check, Clock3, FileText, LoaderCircle,
  RotateCcw, Search, Sparkles, Trash2, UploadCloud,
} from "lucide-react";

import { ApiError, api } from "./api";
import type { KnowledgeAnswer, KnowledgeCitation, KnowledgeDocument, KnowledgeSearchResult } from "./api";
import { useAuth } from "./auth-context";

function formatBytes(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(new Date(value));
}

function StatusLabel({ status }: { status: KnowledgeDocument["status"] }) {
  const Icon = status === "completed" ? Check : status === "failed" ? AlertCircle : status === "queued" ? Clock3 : LoaderCircle;
  return <span className={`kb-status kb-status-${status}`}><Icon size={13} className={status === "processing" ? "kb-spin" : ""} />{status}</span>;
}

function SourceCard({ source }: { source: KnowledgeCitation }) {
  return (
    <article className="kb-source-card">
      <div className="kb-source-head">
        <span className="kb-source-label">[{source.label}]</span>
        <span className="kb-source-score">{Math.round(source.relevance_score * 100)}% match</span>
      </div>
      <strong>{source.filename}{source.page_number ? ` - page ${source.page_number}` : ` - section ${source.chunk_index + 1}`}</strong>
      <p>{source.excerpt}</p>
    </article>
  );
}

export function KnowledgeBasePage() {
  const { session } = useAuth();
  const token = session?.access_token;
  const fileInput = useRef<HTMLInputElement>(null);
  const [documentState, setDocumentState] = useState<{ token: string; items: KnowledgeDocument[] }>({ token: "", items: [] });
  const [loadedToken, setLoadedToken] = useState("");
  const [pollEpoch, setPollEpoch] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [answering, setAnswering] = useState(false);
  const [searchResult, setSearchResult] = useState<KnowledgeSearchResult | null>(null);
  const [answerResult, setAnswerResult] = useState<KnowledgeAnswer | null>(null);
  const [error, setError] = useState("");
  const [expandedId, setExpandedId] = useState("");
  const isAdmin = session?.current_organization.role === "business_admin";

  const refreshDocuments = useCallback(async () => {
    if (!session) return;
    try {
      const result = await api.knowledgeDocuments(session.access_token);
      setDocumentState({ token: session.access_token, items: result });
      setError("");
      setLoadedToken(session.access_token);
      return result;
    } catch (reason: unknown) {
      setError(reason instanceof ApiError ? reason.message : "Knowledge documents could not be loaded.");
      setLoadedToken(session.access_token);
      return [];
    }
  }, [session]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    let timer: number | undefined;
    const poll = async () => {
      let result: KnowledgeDocument[];
      try {
        result = await api.knowledgeDocuments(token);
      } catch (reason: unknown) {
        if (active) {
          setError(reason instanceof ApiError ? reason.message : "Knowledge documents could not be loaded.");
          setLoadedToken(token);
        }
        return;
      }
      if (!active) return;
      setDocumentState({ token, items: result });
      setLoadedToken(token);
      if (result.some((document) => document.status === "queued" || document.status === "processing")) {
        timer = window.setTimeout(() => void poll(), 2500);
      }
    };
    void poll();
    return () => {
      active = false;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [token, pollEpoch]);

  async function uploadFile(file?: File) {
    if (!file || !session) return;
    setError("");
    setUploading(true);
    try {
      await api.uploadKnowledgeDocument(session.access_token, file);
      await refreshDocuments();
      setPollEpoch((current) => current + 1);
    } catch (reason: unknown) {
      setError(reason instanceof ApiError ? reason.message : "The document could not be uploaded.");
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || !query.trim()) return;
    setSearching(true);
    setError("");
    setSearchResult(null);
    setAnswerResult(null);
    try {
      setSearchResult(await api.searchKnowledgeBase(session.access_token, query.trim()));
    } catch (reason: unknown) {
      setError(reason instanceof ApiError ? reason.message : "Knowledge search could not be completed.");
    } finally {
      setSearching(false);
    }
  }

  async function generateAnswer() {
    if (!session || !query.trim()) return;
    setAnswering(true);
    setError("");
    setAnswerResult(null);
    try {
      setAnswerResult(await api.answerFromKnowledgeBase(session.access_token, query.trim()));
    } catch (reason: unknown) {
      setError(reason instanceof ApiError ? reason.message : "A cited answer could not be generated.");
    } finally {
      setAnswering(false);
    }
  }

  async function removeDocument(document: KnowledgeDocument) {
    if (!session || !window.confirm(`Delete “${document.filename}” and all of its indexed chunks?`)) return;
    setError("");
    try {
      await api.deleteKnowledgeDocument(session.access_token, document.id);
      setDocumentState((current) => ({
        token: current.token,
        items: current.items.filter((item) => item.id !== document.id),
      }));
      if (expandedId === document.id) setExpandedId("");
    } catch (reason: unknown) {
      setError(reason instanceof ApiError ? reason.message : "The document could not be deleted.");
    }
  }

  async function retryDocument(documentId: string) {
    if (!session) return;
    setError("");
    try {
      await api.retryKnowledgeDocument(session.access_token, documentId);
      await refreshDocuments();
      setPollEpoch((current) => current + 1);
    } catch (reason: unknown) {
      setError(reason instanceof ApiError ? reason.message : "The document could not be retried.");
    }
  }

  const documents = documentState.token === token ? documentState.items : [];
  const indexedCount = documents.filter((document) => document.status === "completed").length;
  const chunkTotal = documents.reduce((total, document) => total + document.chunk_count, 0);
  const listLoading = Boolean(token) && loadedToken !== token;

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="page-eyebrow">WORKSPACE KNOWLEDGE</div>
          <h1>Knowledge Base</h1>
          <p>Manage trusted business documents and test what your assistant can retrieve.</p>
        </div>
        {isAdmin && <div className="heading-action">
          <button className="primary-button kb-upload-top" onClick={() => fileInput.current?.click()} disabled={uploading}>
            {uploading ? <LoaderCircle className="kb-spin" size={15} /> : <UploadCloud size={15} />}
            {uploading ? "Uploading document" : "Upload document"}
          </button>
          <input
            ref={fileInput}
            className="kb-hidden-input"
            type="file"
            accept=".pdf,.txt,.md,.markdown,application/pdf,text/plain,text/markdown"
            aria-label="Choose a PDF, TXT, or Markdown document"
            onChange={(event) => void uploadFile(event.currentTarget.files?.[0])}
          />
        </div>}
      </div>

      {error && <div className="error-banner" role="alert"><AlertCircle size={15} />{error}</div>}

      <section className="kb-summary-grid" aria-label="Knowledge base summary">
        <article className="kb-summary-card"><span className="kb-summary-icon"><FileText size={17} /></span><span><small>Documents</small><strong>{documents.length}</strong></span></article>
        <article className="kb-summary-card"><span className="kb-summary-icon kb-summary-indexed"><BookOpenCheck size={17} /></span><span><small>Indexed</small><strong>{indexedCount}</strong></span></article>
        <article className="kb-summary-card"><span className="kb-summary-icon kb-summary-chunks"><Sparkles size={17} /></span><span><small>Searchable chunks</small><strong>{chunkTotal.toLocaleString()}</strong></span></article>
      </section>

      <div className="kb-content-grid">
        <section className="panel kb-library-panel">
            <div className="kb-panel-heading">
            <div><h2>Workspace documents</h2><p>PDF, TXT, and Markdown · Tenant-scoped processing</p></div>
            <span className="count-chip">{documents.length} {documents.length === 1 ? "file" : "files"}</span>
          </div>
          {listLoading ? <div className="loading-card">Loading workspace documents…</div> : documents.length === 0 ? (
            <div className="kb-empty-state">
              <span className="kb-empty-icon"><UploadCloud size={23} /></span>
              <strong>Your knowledge base is ready</strong>
              <span>Upload a business document to begin indexing workspace knowledge.</span>
              {isAdmin && <button className="secondary-button" onClick={() => fileInput.current?.click()}>Choose a document <ArrowUpRight size={14} /></button>}
            </div>
          ) : <div className="kb-document-list">
            {documents.map((document) => (
              <article className="kb-document-row" key={document.id}>
                <span className={`kb-file-icon kb-file-${document.file_extension.slice(1)}`}><FileText size={17} /></span>
                <div className="kb-document-main">
                  <button className="kb-document-name" onClick={() => setExpandedId(expandedId === document.id ? "" : document.id)} aria-expanded={expandedId === document.id}>{document.filename}</button>
                  <span className="kb-document-meta">{formatBytes(document.file_size_bytes)} <span>·</span> Added {formatDate(document.created_at)}</span>
                </div>
                <StatusLabel status={document.status} />
                <div className="kb-document-actions">
                  {document.status === "failed" && isAdmin && <button className="kb-icon-action" aria-label={`Retry ${document.filename}`} onClick={() => void retryDocument(document.id)}><RotateCcw size={15} /></button>}
                  {isAdmin && <button className="kb-icon-action kb-delete-action" aria-label={`Delete ${document.filename}`} onClick={() => void removeDocument(document)}><Trash2 size={15} /></button>}
                </div>
                {expandedId === document.id && <div className="kb-document-details">
                  <div><span>File type</span><strong>{document.content_type}</strong></div>
                  <div><span>Size</span><strong>{formatBytes(document.file_size_bytes)}</strong></div>
                  <div><span>Indexed chunks</span><strong>{document.chunk_count}</strong></div>
                  <div><span>Embedding profile</span><strong>{document.embedding_provider && document.embedding_model ? `${document.embedding_provider} · ${document.embedding_model} · ${document.embedding_dimensions}d` : "—"}</strong></div>
                  {document.processing_error && <p role="alert"><AlertCircle size={14} />{document.processing_error}</p>}
                </div>}
              </article>
            ))}
          </div>}
          {isAdmin && documents.length > 0 && <button className="kb-upload-secondary" onClick={() => fileInput.current?.click()} disabled={uploading}><UploadCloud size={15} /> Add another document</button>}
        </section>

        <section className="panel kb-retrieval-panel">
          <div className="kb-panel-heading">
            <div><h2>Test retrieval</h2><p>Search indexed sources or draft an answer with citations.</p></div>
            <span className="kb-retrieval-mark"><Search size={16} /></span>
          </div>
          <form className="kb-query-form" onSubmit={(event) => void search(event)}>
            <label htmlFor="kb-query">Ask a question about your documents</label>
            <textarea id="kb-query" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="e.g. What is your return window?" maxLength={1000} rows={4} />
            <div className="kb-query-actions">
              <button type="submit" className="secondary-button" disabled={searching || !query.trim()}>
                {searching ? <LoaderCircle className="kb-spin" size={14} /> : <Search size={14} />}
                {searching ? "Searching" : "Find sources"}
              </button>
              <button type="button" className="primary-button" onClick={() => void generateAnswer()} disabled={answering || !query.trim()}>
                {answering ? <LoaderCircle className="kb-spin" size={14} /> : <Sparkles size={14} />}
                {answering ? "Generating" : "Draft cited answer"}
              </button>
            </div>
          </form>

          {answerResult && <div className="kb-answer-result" aria-live="polite">
            <div className="kb-result-title"><Sparkles size={15} /> Grounded response</div>
            {answerResult.answer ? <p className="kb-answer-text">{answerResult.answer}</p> : <p className="kb-no-answer">No relevant indexed passages were found, so an answer was not generated.</p>}
            {answerResult.citations.length > 0 && <div className="kb-citation-list"><h3>Sources</h3>{answerResult.citations.map((source) => <SourceCard key={source.chunk_id} source={source} />)}</div>}
          </div>}

          {searchResult && !answerResult && <div className="kb-search-result" aria-live="polite">
            <div className="kb-result-title"><Search size={15} /> Retrieved sources <span>{searchResult.sources.length}</span></div>
            {searchResult.sources.length ? <div className="kb-source-list">{searchResult.sources.map((source) => <SourceCard key={source.chunk_id} source={source} />)}</div> : <div className="kb-no-results">No passages matched this question. Try a different wording or add more documents.</div>}
          </div>}
        </section>
      </div>

      {!isAdmin && <p className="kb-read-only-note">You can search this workspace knowledge base. Business Admins manage uploads and deletion.</p>}
    </>
  );
}
