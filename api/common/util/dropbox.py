import os
from sys import getdefaultencoding

import dropbox
from dropbox import dropbox_client
from dropbox.exceptions import ApiError

from api.common.util.aws_parameter_store import get_parameter_by_key

UPLOAD_MAXIMUM_SIZE = 1500000
# ROOT_NAMESPACE_ID = "12116393185"
ROOT_NAMESPACE_ID = "12112676321"


def get_client():
    # long-lived token 기준 ROOT
    access_token = get_parameter_by_key(parameter_name="common-dropbox-access-token")
    dbx = dropbox_client.Dropbox(access_token)
    root_namespace_info = {
        "Dropbox-API-Path-Root": f'{{".tag": "namespace_id", "namespace_id": "{ROOT_NAMESPACE_ID}"}}'
    }
    dbx._headers = root_namespace_info
    return dbx


def get_metadata(path: str):
    dbx = get_client()
    path = path.rstrip("/")
    try:
        return dbx.files_get_metadata(path=path)
    except ApiError as e:
        raise e


def get_sub_files(path: str):
    dbx = get_client()
    path = path.rstrip("/")
    try:
        ls_path = dbx.files_list_folder(path)
        sub_files = ls_path.entries
        while ls_path.has_more:
            ls_path = dbx.files_list_folder_continue(ls_path.cursor)
            sub_files.extend(ls_path.entries)
        return sub_files
    except ApiError as e:
        raise e


def download(path: str, dst=None):
    dbx = get_client()
    path = path.rstrip("/")
    if dst:
        meta = dbx.files_download_to_file(download_path=dst, path=path)
        return meta
    else:
        meta, response = dbx.files_download(path=path)
        return meta, response


def create_folder(path: str, autorename=False):
    dbx = get_client()
    path = path.rstrip("/")
    dbx.files_create_folder_v2(path=path, autorename=autorename)


def create_file(path: str, content="", autorename=False):
    dbx = get_client()
    if isinstance(content, str):
        content = content.encode(getdefaultencoding())
    dbx.files_upload(f=content, path=path, autorename=autorename)


def upload_file(file_path: str, dropbox_path: str, autorename=False):
    if os.path.getsize(file_path) > UPLOAD_MAXIMUM_SIZE:
        return
    try:
        with open(file_path, "rb") as f:
            content = f.read()
        create_file(path=dropbox_path, content=content, autorename=autorename)
    except ApiError as e:
        raise e


def upload_v2(
    file_path,
    dropbox_path,
    chunk_size=4 * 1024 * 1024,
):
    dbx = get_client()
    with open(file_path, "rb") as f:
        file_size = os.path.getsize(file_path)
        if file_size <= chunk_size:
            dbx.files_upload(f.read(), dropbox_path, mode=dropbox.files.WriteMode.overwrite)
        else:
            upload_session_start_result = dbx.files_upload_session_start(f.read(chunk_size))
            cursor = dropbox.files.UploadSessionCursor(
                session_id=upload_session_start_result.session_id,
                offset=f.tell(),
            )
            commit = dropbox.files.CommitInfo(path=dropbox_path, mode=dropbox.files.WriteMode.overwrite)
            while f.tell() < file_size:
                if (file_size - f.tell()) <= chunk_size:
                    dbx.files_upload_session_finish(f.read(chunk_size), cursor, commit)
                else:
                    dbx.files_upload_session_append_v2(f.read(chunk_size), cursor)
                    cursor.offset = f.tell()
