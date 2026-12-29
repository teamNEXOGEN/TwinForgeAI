export default function SensorQualityBadge({ quality = 'ok' }) {
  return <span className={`badge ${quality}`}>{quality}</span>;
}
