import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";

const STATUS_CLASS = {
  COMPLETED: "ok",
  NEEDS_REVIEW: "warn",
  FAILED: "bad",
  PROCESSING: "info",
  UPLOADED: "info",
};

export default function App() {
  const [docs, setDocs] = useState([]);
  const [stats, setStats] = useState(null);
  const [selected, setSelected] = useState(null);
  const [query, setQuery] = useState("");
  const [semantic, setSemantic] = useState(false);
  const [searchResults, setSearchResults] = useState(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({});
  const PAGE = 20;
  const [page, setPage] = useState(0);
  const [total, setTotal] = useState(0);

  const refresh = useCallback(async () => {
    try {
      const params = { skip: page * PAGE, limit: PAGE };
      if (statusFilter) params.status = statusFilter;
      const [list, st] = await Promise.all([api.list(params), api.stats()]);
      setDocs(Array.isArray(list) ? list : list.items || []);
      setTotal(Array.isArray(list) ? list.length : list.total || 0);
      setStats(st);
    } catch (e) {
      setNotice("Backend not reachable — start it on port 8000. " + e.message);
    }
  }, [statusFilter, page]);

  useEffect(() => {
    refresh();
  }, [refresh]);
  useEffect(() => {
    if (!docs.some((d) => d.status === "PROCESSING" || d.status === "UPLOADED"))
      return;
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [docs, refresh]);

  async function onFiles(files) {
    if (!files.length) return;
    setNotice("Uploading " + files.length + " file(s)…");
    try {
      const uploaded = await api.upload(files);
      setNotice(
        `Uploaded ${uploaded.length} file(s) — processing in background.`,
      );
      refresh();
    } catch (e) {
      setNotice("Upload failed: " + e.message);
    }
  }

  async function openDoc(id) {
    const d = await api.get(id);
    setSelected(d);
    setForm(d.extraction || {});
  }

  async function doSearch(e) {
    e.preventDefault();
    const r = await api.search({
      q: query,
      semantic: semantic ? "true" : "false",
      limit: 100,
    });
    setSearchResults(r.results);
  }

  async function saveCorrection() {
    const patch = {};
    for (const k of [
      "invoice_number",
      "invoice_date",
      "supplier_name",
      "customer_name",
      "currency",
    ]) {
      if (form[k] !== undefined) patch[k] = form[k] || null;
    }
    for (const k of ["subtotal", "tax", "total"]) {
      if (form[k] !== undefined && form[k] !== "" && form[k] !== null)
        patch[k] = Number(form[k]);
    }
    if (form.line_items !== undefined) {
      patch.line_items = (form.line_items || []).map((it) => ({
        description: it.description || null,
        quantity:
          it.quantity === "" || it.quantity == null
            ? null
            : Number(it.quantity),
        unit_price:
          it.unit_price === "" || it.unit_price == null
            ? null
            : Number(it.unit_price),
        amount:
          it.amount === "" || it.amount == null ? null : Number(it.amount),
      }));
    }
    try {
      const updated = await api.correct(selected.id, patch);
      setSelected(updated);
      setForm(updated.extraction || {});
      setNotice("Correction saved and re-validated.");
      refresh();
    } catch (e) {
      setNotice("Correction failed: " + e.message);
    }
  }

  function setLineItem(i, key, value) {
    const items = [...(form.line_items || [])];
    items[i] = { ...items[i], [key]: value };
    setForm({ ...form, line_items: items });
  }
  function addLineItem() {
    setForm({
      ...form,
      line_items: [
        ...(form.line_items || []),
        { description: "", quantity: 1, unit_price: 0, amount: 0 },
      ],
    });
  }
  function removeLineItem(i) {
    setForm({
      ...form,
      line_items: (form.line_items || []).filter((_, j) => j !== i),
    });
  }

  async function reprocess(id) {
    await api.reprocess(id);
    setNotice("Reprocessing started.");
    refresh();
  }

  async function removeDoc(id) {
    if (!confirm("Delete this document?")) return;
    await api.remove(id);
    setSelected(null);
    setNotice("Deleted.");
    refresh();
  }

  const rows =
    searchResults !== null
      ? searchResults.map((r) => ({
          id: r.document_id,
          filename: r.filename,
          status: r.status,
          supplier: r.supplier,
          invoice: r.invoice_number,
          total: r.total,
        }))
      : docs.map((d) => ({
          id: d.id,
          filename: d.filename,
          status: d.status,
          supplier: d.extraction?.supplier_name,
          invoice: d.extraction?.invoice_number,
          total: d.extraction?.total,
        }));

  return (
    <div className="app">
      <header>
        <h1>AI Document Intelligence</h1>
        <p>Upload invoices — extract, validate, search.</p>
      </header>
      {stats && (
        <div className="stats">
          <div className="stat">
            <span>Total documents</span>
            <b>{stats.total_documents}</b>
          </div>
          <div className="stat">
            <span>Needs review</span>
            <b>{stats.needs_review}</b>
          </div>
          <div className="stat">
            <span>Avg confidence</span>
            <b>{stats.avg_confidence ?? "—"}</b>
          </div>
          <div className="stat">
            <span>Total amount</span>
            <b>{stats.total_amount}</b>
          </div>
        </div>
      )}
      {notice && <div className="notice">{notice}</div>}

      <section
        className="card"
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          onFiles([...e.dataTransfer.files]);
        }}
      >
        <h2>Upload documents</h2>
        <p className={dragOver ? "drop active" : "drop"}>
          <b>Drag &amp; drop files here</b>
          <br />
          PDF, JPG, PNG, TIFF, XLSX, XLS or CSV — or choose files below
        </p>
        <input
          type="file"
          multiple
          accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv"
          onChange={(e) => onFiles([...e.target.files])}
        />
      </section>

      <section className="card">
        <form onSubmit={doSearch} className="search">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search filename, supplier, invoice no, text…"
          />
          <label>
            <input
              type="checkbox"
              checked={semantic}
              onChange={(e) => setSemantic(e.target.checked)}
            />{" "}
            Semantic search
          </label>
          <button type="submit" className="primary">
            Search
          </button>
          {searchResults !== null && (
            <button
              type="button"
              onClick={() => {
                setSearchResults(null);
                setQuery("");
              }}
            >
              Clear
            </button>
          )}
        </form>
        <label>
          Status filter&nbsp;
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All</option>
            <option>COMPLETED</option>
            <option>NEEDS_REVIEW</option>
            <option>FAILED</option>
            <option>PROCESSING</option>
          </select>
        </label>
      </section>

      <section className="card">
        <h2>
          {searchResults !== null
            ? `Search results (${rows.length})`
            : `Documents (${total})`}
        </h2>
        {rows.length === 0 && <p>No documents found.</p>}
        <table>
          <thead>
            <tr>
              <th>File</th>
              <th>Status</th>
              <th>Supplier</th>
              <th>Invoice</th>
              <th>Total</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.id}>
                <td>{d.filename}</td>
                <td>
                  <span className={"badge " + (STATUS_CLASS[d.status] || "")}>
                    {d.status}
                  </span>
                </td>
                <td>{d.supplier || "—"}</td>
                <td>{d.invoice || "—"}</td>
                <td>{d.total ?? "—"}</td>
                <td>
                  <button onClick={() => openDoc(d.id)}>View</button>{" "}
                  <button onClick={() => reprocess(d.id)}>Reprocess</button>{" "}
                  <button onClick={() => removeDoc(d.id)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {searchResults === null && total > PAGE && (
          <p>
            <button disabled={page === 0} onClick={() => setPage(page - 1)}>
              Previous
            </button>{" "}
            Page {page + 1} of {Math.ceil(total / PAGE)}{" "}
            <button
              disabled={(page + 1) * PAGE >= total}
              onClick={() => setPage(page + 1)}
            >
              Next
            </button>
          </p>
        )}
      </section>

      {selected && (
        <section className="card detail">
          <h2>
            {selected.filename}{" "}
            <span className={"badge " + (STATUS_CLASS[selected.status] || "")}>
              {selected.status}
            </span>
          </h2>
          {selected.validation_errors?.length > 0 && (
            <div className="errors">
              <h3>Validation errors</h3>
              <ul>
                {selected.validation_errors.map((e, i) => (
                  <li key={i}>
                    <b>{e.rule}</b> ({e.field}): {e.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <h3>Extracted data (JSON)</h3>
          <pre>{JSON.stringify(selected.extraction, null, 2)}</pre>
          <h3>Correct values</h3>
          <div className="form">
            {[
              "invoice_number",
              "invoice_date",
              "supplier_name",
              "customer_name",
              "currency",
            ].map((k) => (
              <label key={k}>
                {k}
                <input
                  value={form[k] ?? ""}
                  onChange={(e) => setForm({ ...form, [k]: e.target.value })}
                />
              </label>
            ))}
            {["subtotal", "tax", "total"].map((k) => (
              <label key={k}>
                {k}
                <input
                  type="number"
                  step="0.01"
                  value={form[k] ?? ""}
                  onChange={(e) => setForm({ ...form, [k]: e.target.value })}
                />
              </label>
            ))}
          </div>
          <button onClick={saveCorrection} className="primary">
            Save correction
          </button>{" "}
          <button onClick={() => setSelected(null)}>Close</button>
          <h3>Line items</h3>
          <table>
            <thead>
              <tr>
                <th>Description</th>
                <th>Qty</th>
                <th>Unit price</th>
                <th>Amount</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {(form.line_items || []).map((it, i) => (
                <tr key={i}>
                  <td>
                    <input
                      value={it.description ?? ""}
                      onChange={(e) =>
                        setLineItem(i, "description", e.target.value)
                      }
                    />
                  </td>
                  <td>
                    <input
                      type="number"
                      step="any"
                      value={it.quantity ?? ""}
                      onChange={(e) =>
                        setLineItem(i, "quantity", e.target.value)
                      }
                    />
                  </td>
                  <td>
                    <input
                      type="number"
                      step="0.01"
                      value={it.unit_price ?? ""}
                      onChange={(e) =>
                        setLineItem(i, "unit_price", e.target.value)
                      }
                    />
                  </td>
                  <td>
                    <input
                      type="number"
                      step="0.01"
                      value={it.amount ?? ""}
                      onChange={(e) => setLineItem(i, "amount", e.target.value)}
                    />
                  </td>
                  <td>
                    <button onClick={() => removeLineItem(i)}>Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <button onClick={addLineItem}>Add line item</button>
          {(form.line_items || []).length === 0 && (
            <p>No line items — add one above.</p>
          )}
          {selected.extracted_text && (
            <>
              <h3>Extracted text</h3>
              <pre className="text">{selected.extracted_text}</pre>
            </>
          )}
        </section>
      )}
    </div>
  );
}
