import Link from "next/link";

export default function Home() {
  return (
    <main className="page">
      <h1>SPBE Gate</h1>
      <p className="muted">Tablet gate keeper</p>
      <nav className="cards">
        <Link className="card" href="/wajah/">
          <strong>Wajah crew</strong>
          <span className="muted">Daftarkan wajah AMT/driver dan tes pengenalan wajah</span>
        </Link>
      </nav>
    </main>
  );
}
