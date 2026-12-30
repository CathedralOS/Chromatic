// One bounded reader per origin profile. A slow consumer never blocks
// network progress. A new reader starts at the next event.
export function networkJournal() {
  let current;
  let closed = false;

  function subscribe() {
    if (closed) throw new Error('Origin session ended');
    if (current) throw new Error('Network events already subscribed');
    let missed = 0;
    const queue = [];
    let pending;
    let done = false;
    function take(event) {
      const value = Object.freeze({...event, missed});
      missed = 0;
      return {value, done: false};
    }
    function finish() {
      done = true;
      queue.length = 0;
      pending?.({done: true});
      pending = undefined;
      if (current?.finish === finish) current = undefined;
    }
    current = {
      finish,
      send(event) {
        if (pending) {
          pending(take(event));
          pending = undefined;
        } else {
          if (queue.length === 128) {
            queue.shift();
            missed++;
          }
          queue.push(event);
        }
      },
    };
    return Object.freeze({
      [Symbol.asyncIterator]() { return this; },
      async next() {
        if (done) return {done: true};
        if (pending) throw new Error('A network event read is already pending');
        if (queue.length) return take(queue.shift());
        return new Promise(resolve => { pending = resolve; });
      },
      async return() {
        finish();
        return {done: true};
      },
    });
  }

  return {
    subscribe,
    emit: event => current?.send(event),
    close() {
      closed = true;
      current?.finish();
    },
  };
}
