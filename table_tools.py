import tkinter as tk

def enhance(tree,root):
    def copy(all_rows=False,whole=False):
        ids=tree.get_children() if all_rows else tree.selection(); rows=[tree.item(i,'values') for i in ids];root.clipboard_clear();root.clipboard_append('\n'.join('\t'.join(map(str,r)) if whole else str(r[0]) for r in rows if r))
    menu=tk.Menu(tree,tearoff=False)
    for label,fn in [('复制选中首列',copy),('复制选中整行',lambda:copy(False,True)),('复制全部首列',lambda:copy(True)),('复制全部整行',lambda:copy(True,True))]:menu.add_command(label=label,command=fn)
    def popup(e):
        i=tree.identify_row(e.y)
        if i and i not in tree.selection():tree.selection_set(i)
        menu.tk_popup(e.x_root,e.y_root)
    tree.bind('<Button-3>',popup);tree.bind('<Control-c>',lambda e:(copy(),'break')[1]);tree.bind('<Control-a>',lambda e:(tree.selection_set(tree.get_children()),'break')[1]);tree.bind('<Double-1>',lambda e:copy())
    def sort(col,rev=False):
        def key(i):
            v=tree.set(i,col)
            try:return (0,float(v))
            except ValueError:return (1,v)
        for n,i in enumerate(sorted(tree.get_children(),key=key,reverse=rev)):tree.move(i,'',n)
        tree.heading(col,command=lambda:sort(col,not rev))
    for c in tree['columns']:tree.heading(c,command=lambda c=c:sort(c))
