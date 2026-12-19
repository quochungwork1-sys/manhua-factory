"""Input channel folders; output remains organized by story title."""
GROUPS=('Manhuavn','Woacomic','Xalosach')
MANUAL=''

def manual_story(folder,root):
    parts=folder.relative_to(root/'input').parts
    return len(parts)==2 and parts[0] in GROUPS

def manual_folders(root):
    base=root/'input'/MANUAL
    return [p for group in GROUPS if (base/group).is_dir() for p in (base/group).iterdir() if p.is_dir() and not p.name.startswith('.')]

def platform_for(folder,root):
    parts=folder.relative_to(root/'input').parts
    if len(parts)>2 and parts[0]==MANUAL:return next((g for g in GROUPS if parts[1].casefold()==g.casefold()),None)
    return next((group for group in GROUPS if len(parts)>1 and parts[0].casefold()==group.casefold()),None)

def payload(root):
    return manual_folders(root)
