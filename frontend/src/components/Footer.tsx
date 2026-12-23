interface FooterProps {
  onOpenEvals: () => void;
}

export function Footer({ onOpenEvals }: FooterProps) {
  return (
    <footer className="footer">
      <p>For research and study. This is not legal advice.</p>
      <p>
        <button type="button" onClick={onOpenEvals}>
          Accuracy benchmark
        </button>
        <a href="/intro.html">Watch the intro</a>
        <span>Created by Abhinav Kashyap</span>
      </p>
    </footer>
  );
}
