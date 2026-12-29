import '../styles/footer.css';

const YEAR = new Date().getFullYear();

export default function Footer() {
  return (
    <footer className="tf-footer" aria-label="Copyright">
      <div className="tf-footer-glow" aria-hidden="true" />
      <div className="tf-footer-inner">
        <div className="tf-footer-brand">
          <img src="/assets/nexogen_mark.png" alt="Team NeXOGeN logo" className="tf-footer-logo" />
          <div>
            <div className="tf-footer-team" aria-label="Team NeXOGeN">
              Team <span className="tf-light">NeXO</span>
              <span className="tf-red">GeN</span>
            </div>
            <div className="tf-footer-sub">AI Critical Infrastructure · Digital Twin &amp; Failure Prediction</div>
          </div>
        </div>

        <div className="tf-footer-copy">
          <span>© {YEAR} Team NeXOGeN. All rights reserved.</span>
          <span className="tf-footer-note">Built with React · FastAPI · Digital Twin Engine</span>
        </div>
      </div>
    </footer>
  );
}
