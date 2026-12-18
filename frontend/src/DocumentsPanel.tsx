import React, { useEffect, useState } from "react";
import { FileText, Upload, Download, CheckCircle2, XCircle } from "lucide-react";

type DocRow = {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  verification_status: string;
};

export function DocumentsPanel({
  apiBase,
  token,
  role,
  title = "Compliance documents",
}: {
  apiBase: string;
  token: string;
  role: string;
  title?: string;
}) {
  const [docs, setDocs] = useState<DocRow[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const r = await fetch(`${apiBase}/api/v1/documents`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!r.ok) throw new Error("Unable to load documents.");
      setDocs(await r.json());
    } catch (e: any) {
      setMsg(e.message || "Unable to load documents.");
    }
  };

  useEffect(() => {
    if (token) load();
  }, [token]);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    setMsg("");
    try {
      const body = new FormData();
      body.append("file", file);
      const r = await fetch(`${apiBase}/api/v1/documents`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body,
      });
      if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        throw new Error(err.detail || `Upload failed (${r.status})`);
      }
      setFile(null);
      setMsg("Document uploaded privately for verification.");
      await load();
    } catch (e: any) {
      setMsg(e.message || "Document upload failed.");
    } finally {
      setBusy(false);
    }
  };

  const download = async (doc: DocRow) => {
    try {
      const r = await fetch(`${apiBase}/api/v1/documents/${doc.id}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!r.ok) throw new Error("Unable to download document.");
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = doc.filename;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e: any) {
      setMsg(e.message || "Download failed.");
    }
  };

  const verify = async (id: string, verification_status: "verified" | "rejected") => {
    try {
      const r = await fetch(`${apiBase}/api/v1/documents/${id}/verification`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ verification_status }),
      });
      if (!r.ok) throw new Error("Verification update failed.");
      await load();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  return (
    <div className="panel wide">
      <p className="eyebrow">PRIVATE FILE VAULT</p>
      <h3>{title}</h3>
      <p className="muted">
        Upload PDF, PNG, or JPEG records (max 5 MB). Stored outside the web root with owner-scoped access.
      </p>
      <div className="action-row">
        <input
          type="file"
          aria-label="Upload compliance document"
          accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
          onChange={(e) => setFile(e.target.files?.[0] || null)}
        />
        <button disabled={!file || busy} onClick={upload}>
          <Upload size={15} /> {busy ? "Uploading…" : "Upload document"}
        </button>
      </div>
      {msg && <div className="workflow-message">{msg}</div>}
      {!docs.length ? (
        <div className="empty">No documents uploaded yet.</div>
      ) : (
        docs.map((d) => (
          <div className="record" key={d.id}>
            <FileText size={15} />
            <span>
              <b>{d.filename}</b>
              <small>
                {d.content_type} · {(d.size_bytes / 1024).toFixed(1)} KB · status:{" "}
                {d.verification_status}
              </small>
            </span>
            <button className="mini" onClick={() => download(d)}>
              <Download size={12} /> Download
            </button>
            {role === "admin" && d.verification_status !== "verified" && (
              <button className="mini" onClick={() => verify(d.id, "verified")}>
                <CheckCircle2 size={12} /> Verify
              </button>
            )}
            {role === "admin" && d.verification_status !== "rejected" && (
              <button className="mini danger" onClick={() => verify(d.id, "rejected")}>
                <XCircle size={12} /> Reject
              </button>
            )}
          </div>
        ))
      )}
    </div>
  );
}
