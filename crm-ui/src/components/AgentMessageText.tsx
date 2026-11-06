/** Render agent text without HTML, with usable HTTPS source/artifact links. */
export function AgentMessageText({ text }: { text: string }) {
  const pieces = text.split(/(\*\*[^*]+\*\*|https:\/\/[^\s<>"`]+)/g);
  return <>{pieces.map((piece, index) => {
    if (piece.startsWith('**') && piece.endsWith('**')) return <b key={index}>{piece.slice(2, -2)}</b>;
    if (piece.startsWith('https://')) {
      const url = piece.replace(/[)\]},.!?،؛]+$/, '');
      const suffix = piece.slice(url.length);
      try {
        const parsed = new URL(url);
        if (!parsed.username && !parsed.password && !/^(localhost|127\.|0\.0\.0\.0$|\[::1\]$)/i.test(parsed.hostname)) {
          return <span key={index}><a href={url} target="_blank" rel="noopener noreferrer">{url}</a>{suffix}</span>;
        }
      } catch { /* Invalid links stay visible as plain text. */ }
    }
    return <span key={index}>{piece}</span>;
  })}</>;
}
