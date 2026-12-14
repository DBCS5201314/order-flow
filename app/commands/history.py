from copy import deepcopy
from time import monotonic

MISSING = object()


class History:
    """Structural snapshots plus small field commands keep typing independent of file size."""
    def __init__(self):
        self.entries = []
        self.index = 0
        self.key = None
        self.last = 0
        self.costs = []

    def barrier(self):
        self.key = None

    def record(self,entry,key=None):
        stamp = monotonic()
        if entry['kind'] == 'field' and key is not None and self.index and self.index == len(self.entries) and key == self.key and stamp-self.last < 1.2:
            self.entries[-1]['after'] = entry['after']
            self.costs[-1] = len(repr(self.entries[-1]))
        else:
            self.entries[self.index:] = [entry]
            self.costs[self.index:] = [len(repr(entry))]
            self.index += 1
        self.key, self.last = key, stamp
        while len(self.entries) > 100 or (len(self.entries) > 1 and sum(self.costs) > 32_000_000):
            self.entries.pop(0)
            self.costs.pop(0)
            self.index -= 1

    def push(self,before,after,label,key=None):
        self.record(dict(kind='state',before=deepcopy(before),after=deepcopy(after),label=label))

    def field(self,group,ident,field,before,after):
        self.record(dict(kind='field',group=group,id=ident,field=field,before=before,after=after),
                    (ident,field) if field == 'content' else None)

    def apply(self,entry,data,side):
        if entry['kind'] == 'state':
            result = deepcopy(entry[side])
            result['metadata'] = deepcopy(data['metadata'])
            return result
        item = next(x for x in data[entry['group']] if x['id'] == entry['id'])
        value = entry[side]
        if value is MISSING:
            item.pop(entry['field'],None)
        else:
            item[entry['field']] = value
        return data

    def undo(self,data):
        self.barrier()
        if self.index:
            self.index -= 1
            return self.apply(self.entries[self.index],data,'before')

    def redo(self,data):
        self.barrier()
        if self.index < len(self.entries):
            result = self.apply(self.entries[self.index],data,'after')
            self.index += 1
            return result
