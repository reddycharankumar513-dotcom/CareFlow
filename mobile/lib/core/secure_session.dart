import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Encrypted session & token store.
/// Medical records are NEVER cached unencrypted in SharedPreferences or plain files.
class SecureSessionStore {
  static const _storage = FlutterSecureStorage(
    aOptions: AndroidOptions(encryptedSharedPreferences: true),
  );

  static const _tokenKey = 'careflow_jwt';
  static const _orgIdKey = 'careflow_org_id';
  static const _roleKey = 'careflow_role_key';

  static Future<void> saveSession({
    required String token,
    required String organizationId,
    required String roleKey,
  }) async {
    await _storage.write(key: _tokenKey, value: token);
    await _storage.write(key: _orgIdKey, value: organizationId);
    await _storage.write(key: _roleKey, value: roleKey);
  }

  static Future<Map<String, String?>> readSession() async {
    return {
      'token': await _storage.read(key: _tokenKey),
      'organizationId': await _storage.read(key: _orgIdKey),
      'roleKey': await _storage.read(key: _roleKey),
    };
  }

  static Future<void> clear() async => _storage.deleteAll();
}
