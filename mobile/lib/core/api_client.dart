import 'dart:convert';
import 'package:http/http.dart' as http;
import 'secure_session.dart';

class CareFlowMobileApi {
  final String baseUrl;
  CareFlowMobileApi({this.baseUrl = const String.fromEnvironment('CAREFLOW_API_URL', defaultValue: 'http://10.0.2.2:8000/api/v1')});

  Future<Map<String, String>> _headers() async {
    final session = await SecureSessionStore.readSession();
    final headers = <String, String>{'Content-Type': 'application/json'};
    if (session['token'] != null) {
      headers['Authorization'] = 'Bearer ${session['token']}';
    }
    if (session['organizationId'] != null) {
      headers['X-Organization-Id'] = session['organizationId']!;
    }
    return headers;
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final resp = await http.post(
      Uri.parse('$baseUrl/auth/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );
    if (resp.statusCode != 200) {
      throw Exception('Login failed: ${resp.body}');
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    final memberships = (data['user']['memberships'] as List<dynamic>);
    final firstMem = memberships.isNotEmpty ? memberships.first : null;
    await SecureSessionStore.saveSession(
      token: data['access_token'] as String,
      organizationId: firstMem != null ? firstMem['organization_id'] as String : '',
      roleKey: firstMem != null ? firstMem['role_key'] as String : 'patient',
    );
    return data;
  }

  Future<dynamic> getJson(String path) async {
    final resp = await http.get(Uri.parse('$baseUrl$path'), headers: await _headers());
    if (resp.statusCode >= 400) {
      throw Exception('API error ${resp.statusCode}: ${resp.body}');
    }
    return jsonDecode(resp.body);
  }
}
