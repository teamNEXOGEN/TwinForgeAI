import '../styles/footer.css';

const YEAR = new Date().getFullYear();

export default function Footer() {
  return (
    <footer className="tf-footer" aria-label="Copyright">
      <div className="tf-footer-glow" aria-hidden="true" />
      <div className="tf-footer-inner">
        <div className="tf-footer-brand">
          <img src="/assets/logo_mark.png" alt="TwinForgeAI logo" className="tf-footer-logo" />
          <div>
            <div className="tf-footer-team">
              Team <span className="tf-blue">Nexo</span>
              <span className="tf-orange">gen</span>
            </div>
            <div className="tf-footer-sub">AI Critical Infrastructure · Digital Twin &amp; Failure Prediction</div>
          </div>
        </div>

        <div className="tf-footer-mid">
          <span className="tf-chip">CHAKRAVYUH 2.0</span>
          <span className="tf-chip tf-chip-alt">GITA Autonomous College, Bhubaneswar</span>
          <span className="tf-chip tf-chip-dim">PS GITACVPS002</span>
        </div>

        <div className="tf-footer-copy">
          <span>© {YEAR} Team Nexogen. All rights reserved.</span>
          <span className="tf-footer-note">Built with React · FastAPI · Digital Twin Engine</span>
        </div>
      </div>
    </footer>
  );
}
