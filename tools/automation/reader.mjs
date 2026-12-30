// A frame may cross any number of stream chunks. Retain only the unread
// suffix of the current chunk in addition to the bounded response.
export function reader(stream) {
  const chunks = stream[Symbol.asyncIterator]();
  let buffer = Buffer.alloc(0);
  return async size => {
    const bytes = Buffer.allocUnsafe(size);
    let offset = 0;
    while (offset < size) {
      if (!buffer.length) {
        const {value, done} = await chunks.next();
        if (done) throw new Error('Truncated native response');
        buffer = value;
      }
      const count = buffer.copy(bytes, offset);
      offset += count;
      buffer = buffer.subarray(count);
    }
    return bytes;
  };
}
