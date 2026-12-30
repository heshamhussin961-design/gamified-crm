type Storage = {
  getItem: (k: string) => Promise<string | null>;
  setItem: (k: string, v: string) => Promise<void>;
  removeItem: (k: string) => Promise<void>;
};
type Index = { generation: string; count: number };
const parse = (value: string | null): Index | null => {
  if (!value) return null;
  try {
    const p = JSON.parse(value);
    return /^[a-z0-9-]+$/.test(p.generation) &&
      Number.isInteger(p.count) &&
      p.count > 0 &&
      p.count <= 100
      ? p
      : null;
  } catch {
    return null;
  }
};
/** Commit a small index last, so a failed secure write never replaces a valid session. */
export function chunkedStorage(raw: Storage): Storage {
  const part = (key: string, index: Index, n: number) =>
    `${key}.${index.generation}.${n}`;
  const clear = async (key: string, index: Index | null) => {
    if (index)
      for (let i = 0; i < index.count; i++)
        await raw.removeItem(part(key, index, i));
  };
  return {
    async getItem(key) {
      const index = parse(await raw.getItem(key));
      if (!index) return null;
      const chunks = [];
      for (let i = 0; i < index.count; i++) {
        const s = await raw.getItem(part(key, index, i));
        if (s === null) return null;
        chunks.push(s);
      }
      return chunks.join("");
    },
    async setItem(key, value) {
      const previous = parse(await raw.getItem(key));
      const current = {
        generation:
          Date.now().toString(36) + "-" + Math.random().toString(36).slice(2),
        count: Math.ceil(value.length / 500) || 1,
      };
      if (current.count > 100) throw new Error("Session is too large");
      try {
        for (let i = 0; i < current.count; i++)
          await raw.setItem(
            part(key, current, i),
            value.slice(i * 500, (i + 1) * 500),
          );
        await raw.setItem(key, JSON.stringify(current));
      } catch (e) {
        await clear(key, current);
        throw e;
      }
      await clear(key, previous);
    },
    async removeItem(key) {
      const index = parse(await raw.getItem(key));
      await raw.removeItem(key);
      await clear(key, index);
    },
  };
}
