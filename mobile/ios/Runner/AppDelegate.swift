import Flutter
import UIKit
import AVKit
import Security
import LocalAuthentication
import DeviceCheck
import firebase_messaging

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  private let sponsoredVideo = CampusSponsoredVideoM27B()
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    FLTFirebaseMessagingPlugin.configureNotificationCenterDelegate()
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    if let registrar = engineBridge.pluginRegistry.registrar(forPlugin: "CampusSponsoredVideoM27B") {
      let channel = FlutterMethodChannel(name: "campuswalk/sponsored-video-m27b", binaryMessenger: registrar.messenger())
      channel.setMethodCallHandler { [weak self] call, result in
        guard let self = self else { result(FlutterError(code: "UNAVAILABLE", message: "Video unavailable", details: nil)); return }
        switch call.method {
        case "stop": self.sponsoredVideo.close(); result(true)
        case "play":
          guard let bytes = call.arguments as? FlutterStandardTypedData, self.sponsoredVideo.open(bytes.data) else {
            result(FlutterError(code: "DENIED", message: "Video unavailable", details: nil)); return
          }
          result(true)
        default: result(FlutterMethodNotImplemented)
        }
      }
    }
    if let registrar = engineBridge.pluginRegistry.registrar(forPlugin: "CampusDevice054") {
      let channel = FlutterMethodChannel(name: "campuswalk/device054", binaryMessenger: registrar.messenger())
      channel.setMethodCallHandler { call, result in
        do {
          switch call.method {
          case "protectLocalRecords":
            // The same app-private Documents directory used by Hive.initFlutter.
            // Never accept a client-supplied path or delete existing records.
            guard call.arguments == nil else { throw CampusDevice054.Failure.invalid }
            var directory = try FileManager.default.url(for: .documentDirectory,
              in: .userDomainMask, appropriateFor: nil, create: true)
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try directory.setResourceValues(values)
            guard try directory.resourceValues(forKeys: [.isExcludedFromBackupKey]).isExcludedFromBackup == true
              else { throw CampusDevice054.Failure.invalid }
            result(true)
          case "vaultAvailable":
            var error: NSError?
            result(LAContext().canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &error))
          case "vaultBiometricKind":
            let context = LAContext()
            var error: NSError?
            guard context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &error) else {
              result("generic"); return
            }
            switch context.biometryType {
            case .faceID: result("face_id")
            case .touchID: result("touch_id")
            default: result("generic")
            }
          case "vaultWrite":
            guard let token = call.arguments as? String else { throw CampusDevice054.Failure.invalid }
            try CampusVault055D.write(token); result(true)
          case "vaultRead":
            DispatchQueue.global(qos: .userInitiated).async {
              do {
                let token = try CampusVault055D.read()
                DispatchQueue.main.async { result(token) }
              } catch {
                DispatchQueue.main.async { result(FlutterError(code: "VAULT", message: "Biometric credential unavailable; sign in again", details: nil)) }
              }
            }
          case "vaultClear": try CampusVault055D.clear(); result(true)
          case "integrity":
            guard #available(iOS 14.0, *), let args = call.arguments as? [String: Any],
              let binding = args["binding"] as? String else { throw CampusDevice054.Failure.invalid }
            CampusAppAttest055D.run(binding, existing: args["apple_key_id"] as? String, result: result)
          case "cancelKeyReplacement": CampusDevice054.cancelReplacement();result(true)
          case "deleteInactiveAlias":
            guard let alias = call.arguments as? String else { throw CampusDevice054.Failure.invalid }
            try CampusDevice054.deleteInactiveAlias(alias);result(true)
          case "currentKeyAlias": result(String(data: CampusDevice054.tag, encoding: .utf8))
          case "selectKeyAlias":
            guard let args = call.arguments as? [String:Any], let alias = args["alias"] as? String else { throw CampusDevice054.Failure.invalid }
            try CampusDevice054.selectAlias(alias); result(true)
          case "beginKeyReplacement": CampusDevice054.beginReplacement(); result(true)
          case "completeKeyReplacement": try CampusDevice054.completeReplacement(); result(true)
          case "publicKey": result(try CampusDevice054.publicKey())
          case "sign":
            guard let data = call.arguments as? FlutterStandardTypedData else { throw CampusDevice054.Failure.invalid }
            result(FlutterStandardTypedData(bytes: try CampusDevice054.sign(data.data)))
          default: result(FlutterMethodNotImplemented)
          }
        } catch { result(FlutterError(code: "DEVICE_KEY", message: "Native device key unavailable", details: nil)) }
      }
    }
  }
}


/// A bounded private, user-initiated video preview. No autoplay or external link.
private final class CampusSponsoredVideoM27B: NSObject, UIAdaptivePresentationControllerDelegate {
  private var player: AVPlayer?
  private weak var sheet: UINavigationController?
  private let file = FileManager.default.temporaryDirectory.appendingPathComponent("cw_ad_m27b.mp4")

  override init() {
    super.init()
    try? FileManager.default.removeItem(at: file)
    NotificationCenter.default.addObserver(self, selector: #selector(close), name: UIApplication.willResignActiveNotification, object: nil)
    NotificationCenter.default.addObserver(self, selector: #selector(close), name: UIScene.willDeactivateNotification, object: nil)
  }
  deinit { NotificationCenter.default.removeObserver(self) }

  func open(_ data: Data) -> Bool {
    guard Thread.isMainThread, !data.isEmpty, data.count <= 8 * 1024 * 1024,
          UIApplication.shared.applicationState == .active, sheet == nil,
          let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first(where: { $0.activationState == .foregroundActive }),
          let root = scene.windows.first(where: { $0.isKeyWindow })?.rootViewController,
          root.presentedViewController == nil else { return false }
    do {
      try data.write(to: file, options: [.atomic, .completeFileProtection])
    } catch { try? FileManager.default.removeItem(at: file); return false }
    let playback = AVPlayer(url: file)
    playback.isMuted = true
    let controls = AVPlayerViewController()
    controls.player = playback
    controls.showsPlaybackControls = true
    controls.allowsPictureInPicturePlayback = false
    let container = UIViewController()
    container.title = "Sponsored video"
    container.navigationItem.rightBarButtonItem = UIBarButtonItem(barButtonSystemItem: .done, target: self, action: #selector(close))
    container.addChild(controls)
    controls.view.frame = container.view.bounds
    controls.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
    container.view.addSubview(controls.view)
    controls.didMove(toParent: container)
    let nav = UINavigationController(rootViewController: container)
    nav.modalPresentationStyle = .pageSheet
    nav.presentationController?.delegate = self
    player = playback; sheet = nav
    root.present(nav, animated: true)
    return true // Playback starts only through the native controls.
  }
  @objc func close() {
    player?.pause(); player?.replaceCurrentItem(with: nil); player = nil
    sheet?.dismiss(animated: false); sheet = nil
    try? FileManager.default.removeItem(at: file)
  }
  func presentationControllerDidDismiss(_ presentationController: UIPresentationController) { close() }
}


private enum CampusDevice054 {
  enum Failure: Error { case invalid }
  static let defaultTag = "campuswalk_device_p256_054"
  static let lock = NSLock()
  static let activeName = "cw055f_device_active_tag"
  static let pendingName = "cw055f_device_pending_tag"
  static var tag: Data { Data((UserDefaults.standard.string(forKey: pendingName) ?? UserDefaults.standard.string(forKey: activeName) ?? defaultTag).utf8) }
  static func selectAlias(_ alias: String) throws {
    lock.lock(); defer { lock.unlock() }
    guard alias == defaultTag || (alias.hasPrefix("campuswalk_055f_") && UUID(uuidString: String(alias.dropFirst("campuswalk_055f_".count))) != nil) else { throw Failure.invalid }
    if let pending = UserDefaults.standard.string(forKey: pendingName), pending != alias { throw Failure.invalid }
    let query: [String: Any] = [kSecClass as String: kSecClassKey, kSecAttrApplicationTag as String: Data(alias.utf8), kSecAttrKeyClass as String: kSecAttrKeyClassPrivate, kSecReturnRef as String: true]
    var found: CFTypeRef?
    guard SecItemCopyMatching(query as CFDictionary, &found) == errSecSuccess else { throw Failure.invalid }
    UserDefaults.standard.set(alias, forKey: activeName)
    UserDefaults.standard.removeObject(forKey: pendingName)
  }
  static func deleteInactiveAlias(_ alias: String) throws {
    lock.lock(); defer { lock.unlock() }
    guard alias.hasPrefix("campuswalk_055f_"), UUID(uuidString: String(alias.dropFirst("campuswalk_055f_".count))) != nil,
          alias != (UserDefaults.standard.string(forKey: activeName) ?? defaultTag),
          alias != UserDefaults.standard.string(forKey: pendingName) else { throw Failure.invalid }
    let query: [String:Any] = [kSecClass as String:kSecClassKey,kSecAttrApplicationTag as String:Data(alias.utf8),kSecAttrKeyClass as String:kSecAttrKeyClassPrivate]
    let status=SecItemDelete(query as CFDictionary)
    guard status==errSecSuccess || status==errSecItemNotFound else { throw Failure.invalid }
  }
  static func cancelReplacement() {
    lock.lock(); defer { lock.unlock() }
    UserDefaults.standard.removeObject(forKey: pendingName)
  }
  static func beginReplacement() {
    lock.lock(); defer { lock.unlock() }
    if UserDefaults.standard.string(forKey: pendingName) == nil {
      UserDefaults.standard.set("campuswalk_055f_" + UUID().uuidString, forKey: pendingName)
    }
  }
  static func completeReplacement() throws {
    lock.lock(); defer { lock.unlock() }
    guard let pending = UserDefaults.standard.string(forKey: pendingName) else { return }
    // A pending key is retained on failure, until verified account recovery completes.
    let query: [String: Any] = [kSecClass as String: kSecClassKey, kSecAttrApplicationTag as String: Data(pending.utf8), kSecAttrKeyClass as String: kSecAttrKeyClassPrivate, kSecReturnRef as String: true]
    var found: CFTypeRef?
    guard SecItemCopyMatching(query as CFDictionary, &found) == errSecSuccess else { throw Failure.invalid }
    UserDefaults.standard.set(pending, forKey: activeName)
    UserDefaults.standard.removeObject(forKey: pendingName)
    // Keep old Keychain alias until authorized cleanup; this phone may be shared.
  }
  static func key() throws -> SecKey {
    lock.lock(); defer { lock.unlock() }
    let query: [String: Any] = [kSecClass as String: kSecClassKey, kSecAttrApplicationTag as String: tag,
      kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom, kSecAttrKeyClass as String: kSecAttrKeyClassPrivate,
      kSecReturnRef as String: true]
    var found: CFTypeRef?
    let status = SecItemCopyMatching(query as CFDictionary, &found)
    if status == errSecSuccess, let found = found { return found as! SecKey }
    guard status == errSecItemNotFound else { throw Failure.invalid }
    guard let access = SecAccessControlCreateWithFlags(nil, kSecAttrAccessibleWhenUnlockedThisDeviceOnly, .privateKeyUsage, nil) else { throw Failure.invalid }
    let attrs: [String: Any] = [kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
      kSecAttrKeySizeInBits as String: 256, kSecAttrTokenID as String: kSecAttrTokenIDSecureEnclave,
      kSecPrivateKeyAttrs as String: [kSecAttrIsPermanent as String: true, kSecAttrApplicationTag as String: tag, kSecAttrAccessControl as String: access]]
    guard let key = SecKeyCreateRandomKey(attrs as CFDictionary, nil) else { throw Failure.invalid }
    return key
  }
  static func publicKey() throws -> String {
    guard let publicKey = SecKeyCopyPublicKey(try key()), let raw = SecKeyCopyExternalRepresentation(publicKey, nil) as Data?, raw.count == 65 else { throw Failure.invalid }
    return "p256:" + raw.base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
  }
  static func sign(_ data: Data) throws -> Data {
    guard !data.isEmpty, data.count <= 8192 else { throw Failure.invalid }
    guard let sig = SecKeyCreateSignature(try key(), .ecdsaSignatureMessageX962SHA256, data as CFData, nil) as Data? else { throw Failure.invalid }
    return sig
  }
}


@available(iOS 14.0, *)
private enum CampusAppAttest055D {
  static func run(_ binding: String, existing: String?, result: @escaping FlutterResult) {
    let service = DCAppAttestService.shared
    let padded = binding.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/") + "="
    guard service.isSupported, let data = Data(base64Encoded: padded), data.count == 32 else {
      result(FlutterError(code: "ATTEST", message: "App Attest unsupported", details: nil)); return
    }
    func finish(_ key: String, _ payload: Data?, _ error: Error?) {
      DispatchQueue.main.async {
        guard error == nil, let payload = payload else {
          result(FlutterError(code: "ATTEST", message: "App Attest unavailable", details: nil)); return
        }
        let token = payload.base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
        result(["provider": "apple", "apple_key_id": key, "token": token])
      }
    }
    if let key = existing, !key.isEmpty {
      service.generateAssertion(key, clientDataHash: data) { payload, error in finish(key, payload, error) }
    } else {
      service.generateKey { key, error in
        guard error == nil, let key = key else { finish("", nil, error); return }
        service.attestKey(key, clientDataHash: data) { payload, error in finish(key, payload, error) }
      }
    }
  }
}


private enum CampusVault055D {
  static let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: "CampusWalk.biometric.vault.055d", kSecAttrAccount as String: "refresh"]
  static func clear() throws {
    let status = SecItemDelete(query as CFDictionary)
    guard status == errSecSuccess || status == errSecItemNotFound else { throw CampusDevice054.Failure.invalid }
  }
  static func write(_ token: String) throws {
    guard !token.isEmpty, token.utf8.count <= 16384,
      let control = SecAccessControlCreateWithFlags(nil, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly, .biometryCurrentSet, nil) else { throw CampusDevice054.Failure.invalid }
    let data = Data(token.utf8)
    let update = SecItemUpdate(query as CFDictionary, [kSecValueData as String: data] as CFDictionary)
    if update == errSecSuccess { return }
    guard update == errSecItemNotFound else { throw CampusDevice054.Failure.invalid }
    var add = query
    add[kSecAttrAccessControl as String] = control
    add[kSecValueData as String] = data
    guard SecItemAdd(add as CFDictionary, nil) == errSecSuccess else { throw CampusDevice054.Failure.invalid }
  }
  static func read() throws -> String? {
    var read = query
    read[kSecReturnData as String] = true
    read[kSecUseOperationPrompt as String] = "Unlock your saved Campus Walk session"
    var output: CFTypeRef?
    let status = SecItemCopyMatching(read as CFDictionary, &output)
    if status == errSecItemNotFound { return nil }
    guard status == errSecSuccess, let data = output as? Data, let token = String(data: data, encoding: .utf8) else { throw CampusDevice054.Failure.invalid }
    return token
  }
}
