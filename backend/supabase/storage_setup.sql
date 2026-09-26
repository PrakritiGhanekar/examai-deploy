-- Run once in Supabase Dashboard > SQL Editor.
-- The bucket stays private. ExamAI's FastAPI service performs authorization
-- before reading an object with its backend-only Supabase secret key.

insert into storage.buckets (
    id,
    name,
    public,
    file_size_limit,
    allowed_mime_types
)
values (
    'examai-uploads',
    'examai-uploads',
    false,
    8388608,
    array['image/jpeg', 'image/png', 'image/webp', 'application/octet-stream']
)
on conflict (id) do update set
    public = excluded.public,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;
